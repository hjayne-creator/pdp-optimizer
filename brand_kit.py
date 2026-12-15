"""Fetch site context and synthesize an initial brand pack from a TLD URL."""

from __future__ import annotations

import html
import json
import re
from html.parser import HTMLParser
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

from clients import suggest_client_id
from llm import generate

USER_AGENT = (
    "Mozilla/5.0 (compatible; DynEcomBrandKit/1.0; +https://github.com/DynEcom/Streamlit)"
)
FETCH_TIMEOUT_SEC = 20
MAX_PAGE_CHARS = 12_000
ABOUT_PATHS = (
    "/about",
    "/about-us",
    "/pages/about",
    "/pages/about-us",
    "/company",
    "/our-story",
)

BRAND_KIT_SYSTEM = """You create initial ecommerce brand packs for a PDP optimizer.

Given scraped site text (and optional sample PDP text), produce a JSON object only
(no markdown fences) with these keys:

- id: short slug (letters, digits, hyphens, underscores)
- display_name: human brand / retailer name
- locale: BCP-47 like en-US or en-GB
- units: one of metric | imperial | imperial_mixed
- site_domain: registrable domain without scheme (e.g. example.com)
- example_pdp: sample product URL if provided or clearly found; else ""
- blacklist: array of competitor/reseller hostnames to avoid (often empty)
- brand_rules: full markdown for brand-rules.md (standing policy overrides)
- style_guide: full markdown for style-guide.md (writing craft / voice)
- open_questions: array of short strings the human should confirm
- rationale: one short paragraph explaining key assumptions

Rules for the markdown files:
- Keep brand-rules and style-guide non-overlapping.
- brand-rules: locale/units, title formula, section shape, comparison policy,
  authority (retailer vs manufacturer), hard claim bans. Policy only.
- style-guide: brand one-liner, voice/tone, copy preferences, terminology.
- Do not invent certifications, absolute claims, or competitor blacklists without evidence.
- If unclear whether the site is a multi-brand retailer or own-brand seller, say so in
  open_questions and pick the safer default (comparison allowed per skill; do not force
  brand lead in titles unless own-brand is clear).
- Prefer conservative defaults: en-US and metric when evidence is thin (unless UK spelling
  / .co.uk strongly suggests en-GB + metric).
- Write brand_rules and style_guide as complete usable drafts, not outlines.
"""


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._chunks: list[str] = []
        self._skip_depth = 0
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript", "svg"}:
            self._skip_depth += 1
        if tag == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg"} and self._skip_depth:
            self._skip_depth -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        text = data.strip()
        if not text:
            return
        if self._in_title and not self.title:
            self.title = text
        self._chunks.append(text)

    def get_text(self) -> str:
        return re.sub(r"\s+", " ", " ".join(self._chunks)).strip()


def normalize_site_url(value: str) -> str:
    """Normalize a TLD or URL to an absolute https homepage URL."""
    text = (value or "").strip()
    if not text:
        raise ValueError("Site URL is required.")
    if "://" not in text:
        text = "https://" + text
    parsed = urlparse(text)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"Invalid site URL: {value!r}")
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return f"https://{host}/"


def site_domain_from_url(url: str) -> str:
    host = urlparse(url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def _fetch_url(url: str) -> tuple[str, str]:
    """Return (final_url, html_text). Raises on failure."""
    req = Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
        },
        method="GET",
    )
    try:
        with urlopen(req, timeout=FETCH_TIMEOUT_SEC) as resp:
            raw = resp.read()
            charset = resp.headers.get_content_charset() or "utf-8"
            final_url = resp.geturl() or url
    except HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code} fetching {url}") from exc
    except URLError as exc:
        raise RuntimeError(f"Could not fetch {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise RuntimeError(f"Timed out fetching {url}") from exc

    try:
        html_text = raw.decode(charset, errors="replace")
    except LookupError:
        html_text = raw.decode("utf-8", errors="replace")
    return final_url, html_text


def _html_to_text(html_text: str) -> tuple[str, str]:
    parser = _TextExtractor()
    try:
        parser.feed(html_text)
        parser.close()
    except Exception:
        # Fall back to crude strip if parser chokes on malformed markup.
        stripped = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", html_text)
        stripped = re.sub(r"(?s)<[^>]+>", " ", stripped)
        text = html.unescape(re.sub(r"\s+", " ", stripped)).strip()
        return "", text[:MAX_PAGE_CHARS]
    text = parser.get_text()
    return parser.title, text[:MAX_PAGE_CHARS]


def _find_about_links(html_text: str, base_url: str) -> list[str]:
    hrefs = re.findall(r"""(?i)href=["']([^"']+)["']""", html_text)
    candidates: list[str] = []
    seen: set[str] = set()
    for href in hrefs:
        low = href.lower()
        if "about" not in low and "our-story" not in low and "company" not in low:
            continue
        if low.startswith(("mailto:", "tel:", "javascript:")):
            continue
        absolute = urljoin(base_url, href)
        if urlparse(absolute).netloc != urlparse(base_url).netloc:
            continue
        if absolute in seen:
            continue
        seen.add(absolute)
        candidates.append(absolute)
        if len(candidates) >= 3:
            break
    return candidates


def fetch_brand_context(
    site_url: str,
    *,
    example_pdp: str = "",
) -> dict[str, Any]:
    """Fetch homepage (+ about / sample PDP when available) and return text context."""
    home_url = normalize_site_url(site_url)
    domain = site_domain_from_url(home_url)
    pages: list[dict[str, str]] = []
    notes: list[str] = []

    try:
        final_home, home_html = _fetch_url(home_url)
        title, text = _html_to_text(home_html)
        pages.append(
            {
                "kind": "homepage",
                "url": final_home,
                "title": title,
                "text": text,
            }
        )
    except RuntimeError as exc:
        raise RuntimeError(str(exc)) from exc

    about_urls = _find_about_links(home_html, final_home)
    for path in ABOUT_PATHS:
        candidate = urljoin(final_home, path)
        if candidate not in about_urls:
            about_urls.append(candidate)

    about_fetched = False
    for about_url in about_urls[:5]:
        try:
            final_about, about_html = _fetch_url(about_url)
            title, text = _html_to_text(about_html)
            if len(text) < 200:
                continue
            pages.append(
                {
                    "kind": "about",
                    "url": final_about,
                    "title": title,
                    "text": text,
                }
            )
            about_fetched = True
            break
        except RuntimeError:
            continue
    if not about_fetched:
        notes.append("No about page retrieved; homepage only.")

    example = (example_pdp or "").strip()
    if example:
        try:
            final_pdp, pdp_html = _fetch_url(example)
            title, text = _html_to_text(pdp_html)
            pages.append(
                {
                    "kind": "example_pdp",
                    "url": final_pdp,
                    "title": title,
                    "text": text,
                }
            )
        except RuntimeError as exc:
            notes.append(f"Sample PDP not retrieved: {exc}")

    return {
        "site_url": home_url,
        "site_domain": domain,
        "suggested_id": suggest_client_id(domain),
        "pages": pages,
        "notes": notes,
        "example_pdp": example,
    }


def _context_for_prompt(context: dict[str, Any]) -> str:
    parts = [
        f"Site URL: {context.get('site_url')}",
        f"Site domain: {context.get('site_domain')}",
        f"Suggested id: {context.get('suggested_id')}",
    ]
    if context.get("example_pdp"):
        parts.append(f"User sample PDP: {context['example_pdp']}")
    for note in context.get("notes") or []:
        parts.append(f"Note: {note}")
    for page in context.get("pages") or []:
        parts.append(
            f"\n--- {page.get('kind')} ({page.get('url')}) ---\n"
            f"Title: {page.get('title') or '(none)'}\n"
            f"{page.get('text') or ''}"
        )
    return "\n".join(parts)


def _extract_json_object(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
    if not match:
        raise ValueError("Model did not return a JSON object for the brand kit.")
    data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise ValueError("Model JSON was not an object.")
    return data


def _coerce_generated_pack(data: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    suggested = context.get("suggested_id") or "brand"
    pack_id = str(data.get("id") or suggested).strip().lower()
    pack_id = suggest_client_id(pack_id) if pack_id else suggested
    units = str(data.get("units") or "metric").strip().lower()
    if units not in {"metric", "imperial", "imperial_mixed"}:
        units = "metric"
    locale = str(data.get("locale") or "en-US").strip() or "en-US"
    blacklist = data.get("blacklist") or []
    if not isinstance(blacklist, list):
        blacklist = []
    open_questions = data.get("open_questions") or []
    if not isinstance(open_questions, list):
        open_questions = [str(open_questions)]
    return {
        "id": pack_id,
        "display_name": str(data.get("display_name") or pack_id).strip() or pack_id,
        "locale": locale,
        "units": units,
        "site_domain": str(data.get("site_domain") or context.get("site_domain") or "").strip(),
        "blacklist": [str(x).strip() for x in blacklist if str(x).strip()],
        "example_pdp": str(
            data.get("example_pdp") or context.get("example_pdp") or ""
        ).strip(),
        "brand_rules": str(data.get("brand_rules") or "").strip(),
        "style_guide": str(data.get("style_guide") or "").strip(),
        "open_questions": [str(x).strip() for x in open_questions if str(x).strip()],
        "rationale": str(data.get("rationale") or "").strip(),
        "source_url": str(context.get("site_url") or ""),
    }


def generate_brand_kit(
    *,
    provider: str,
    model: str,
    api_key: str,
    context: dict[str, Any],
) -> dict[str, Any]:
    """Call the LLM and return {pack, open_questions, rationale, usage}."""
    user_prompt = (
        "Create an initial brand pack from this site research context.\n\n"
        + _context_for_prompt(context)
    )
    result = generate(
        provider=provider,
        model=model,
        api_key=api_key,
        system_prompt=BRAND_KIT_SYSTEM,
        user_prompt=user_prompt,
        temperature=0.2,
    )
    data = _extract_json_object(result["content"])
    pack = _coerce_generated_pack(data, context)
    if not pack["brand_rules"] or not pack["style_guide"]:
        raise ValueError("Generated pack is missing brand_rules or style_guide.")
    return {
        "pack": pack,
        "open_questions": pack.pop("open_questions", []),
        "rationale": pack.pop("rationale", ""),
        "usage": {
            "input_tokens": result.get("input_tokens"),
            "output_tokens": result.get("output_tokens"),
            "total_tokens": result.get("total_tokens"),
            "cached_input_tokens": result.get("cached_input_tokens"),
            "cost_usd": result.get("cost_usd"),
            "pricing_note": result.get("pricing_note"),
        },
        "raw_content": result.get("content"),
    }
