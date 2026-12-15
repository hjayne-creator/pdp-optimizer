"""Load per-client brand packs from clients/<id>/ and the env user store.

Git-seeded packs under clients/ are read-only seeds. User packs live in Neon
(or data/brand_packs/ locally) via storage.py and never sync across environments.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from storage import list_brand_packs, load_brand_pack

CLIENTS_DIR = Path(__file__).resolve().parent / "clients"

REQUIRED_FILES = ("config.yaml", "brand-rules.md", "style-guide.md")


def _strip_frontmatter(raw: str) -> str:
    text = raw.strip()
    if not text.startswith("---"):
        return text
    parts = text.split("---", 2)
    return parts[2].strip() if len(parts) >= 3 else text


def validate_client_id(client_id: str) -> str:
    """Return a normalized (lowercase) client id or raise ValueError."""
    if not client_id or "/" in client_id or "\\" in client_id or ".." in client_id:
        raise ValueError(f"Invalid client id: {client_id!r}")
    normalized = client_id.strip().lower()
    if not normalized or not all(c.isalnum() or c in "-_" for c in normalized):
        raise ValueError(
            f"Invalid client id: {client_id!r}. Use letters, digits, hyphens, or underscores."
        )
    return normalized


def suggest_client_id(domain_or_name: str) -> str:
    """Slugify a domain or display name into a candidate client id."""
    text = (domain_or_name or "").strip().lower()
    text = text.removeprefix("https://").removeprefix("http://")
    text = text.split("/")[0]
    if text.startswith("www."):
        text = text[4:]
    # Prefer registrable-looking label before TLD when given a host.
    if "." in text and " " not in text:
        parts = text.split(".")
        if len(parts) >= 2:
            text = parts[-2] if parts[-2] not in {"co", "com", "net", "org"} else parts[0]
    slug = "".join(c if c.isalnum() or c in "-_" else "-" for c in text)
    slug = "-".join(p for p in slug.split("-") if p)
    return slug[:60] or "brand"


def list_disk_client_ids() -> list[str]:
    if not CLIENTS_DIR.is_dir():
        return []
    ids: list[str] = []
    for path in sorted(CLIENTS_DIR.iterdir()):
        if path.is_dir() and (path / "config.yaml").exists():
            ids.append(path.name)
    return ids


def is_disk_client(client_id: str) -> bool:
    try:
        client_id = validate_client_id(client_id)
    except ValueError:
        return False
    client_dir = (CLIENTS_DIR / client_id).resolve()
    try:
        client_dir.relative_to(CLIENTS_DIR.resolve())
    except ValueError:
        return False
    return client_dir.is_dir() and (client_dir / "config.yaml").exists()


def list_client_ids(*, include_drafts: bool = False) -> list[str]:
    """Union of git seeds and this environment's user packs.

    Drafts are omitted by default so New Optimization only sees active packs.
    """
    ids = set(list_disk_client_ids())
    for item in list_brand_packs():
        pack_id = item.get("id") or ""
        if not pack_id or is_disk_client(pack_id):
            continue
        if include_drafts or item.get("status") == "active":
            ids.add(pack_id)
    return sorted(ids)


def client_id_available(client_id: str) -> bool:
    """False when the id collides with a disk seed or an existing user pack."""
    try:
        client_id = validate_client_id(client_id)
    except ValueError:
        return False
    if is_disk_client(client_id):
        return False
    return load_brand_pack(client_id) is None


def _load_disk_client(client_id: str) -> dict[str, Any]:
    client_dir = (CLIENTS_DIR / client_id).resolve()
    try:
        client_dir.relative_to(CLIENTS_DIR.resolve())
    except ValueError as exc:
        raise ValueError(f"Invalid client id: {client_id!r}") from exc
    if not client_dir.is_dir():
        raise FileNotFoundError(f"Client pack not found: {client_id}")

    missing = [name for name in REQUIRED_FILES if not (client_dir / name).exists()]
    if missing:
        raise FileNotFoundError(
            f"Client pack `{client_id}` is missing: {', '.join(missing)}"
        )

    config_raw = yaml.safe_load((client_dir / "config.yaml").read_text(encoding="utf-8"))
    if not isinstance(config_raw, dict):
        raise ValueError(f"Client config must be a mapping: {client_id}")

    config = {
        "id": str(config_raw.get("id") or client_id),
        "display_name": str(config_raw.get("display_name") or client_id),
        "locale": str(config_raw.get("locale") or "en-US"),
        "units": str(config_raw.get("units") or "metric"),
        "site_domain": str(config_raw.get("site_domain") or ""),
        "blacklist": list(config_raw.get("blacklist") or []),
        "example_pdp": str(config_raw.get("example_pdp") or ""),
    }

    brand_rules = _strip_frontmatter(
        (client_dir / "brand-rules.md").read_text(encoding="utf-8")
    )
    style_guide = _strip_frontmatter(
        (client_dir / "style-guide.md").read_text(encoding="utf-8")
    )

    return {
        "config": config,
        "brand_rules": brand_rules,
        "style_guide": style_guide,
        "path": str(client_dir),
        "origin": "disk",
        "status": "active",
        "source": "disk",
        "source_url": "",
        "editable": False,
    }


def _pack_from_user(pack: dict[str, Any]) -> dict[str, Any]:
    pack_id = pack["id"]
    config = {
        "id": pack_id,
        "display_name": pack.get("display_name") or pack_id,
        "locale": pack.get("locale") or "en-US",
        "units": pack.get("units") or "metric",
        "site_domain": pack.get("site_domain") or "",
        "blacklist": list(pack.get("blacklist") or []),
        "example_pdp": pack.get("example_pdp") or "",
    }
    return {
        "config": config,
        "brand_rules": pack.get("brand_rules") or "",
        "style_guide": pack.get("style_guide") or "",
        "path": f"user:{pack_id}",
        "origin": "user",
        "status": pack.get("status") or "draft",
        "source": pack.get("source") or "generated",
        "source_url": pack.get("source_url") or "",
        "editable": True,
        "created_at": pack.get("created_at") or "",
        "updated_at": pack.get("updated_at") or "",
    }


def load_client(client_id: str) -> dict[str, Any]:
    """Return config + brand_rules + style_guide for a client pack.

    Disk seeds win when both a seed and a user pack share an id (v1 blocks
    creating that clash). Raises FileNotFoundError or ValueError when missing/invalid.
    """
    client_id = validate_client_id(client_id)

    if is_disk_client(client_id):
        return _load_disk_client(client_id)

    pack = load_brand_pack(client_id)
    if pack:
        return _pack_from_user(pack)

    raise FileNotFoundError(f"Client pack not found: {client_id}")


def locale_tone_label(locale: str) -> str:
    """Short phrase used in fallback tone instructions."""
    normalized = (locale or "").lower().replace("_", "-")
    if normalized.startswith("en-gb") or normalized in {"en-uk", "uk"}:
        return "clear UK/EN professional ecommerce tone"
    if normalized.startswith("en-us") or normalized in {"en", "en-us"}:
        return "clear US English professional ecommerce tone"
    return "clear professional ecommerce tone"


def units_preference_label(units: str) -> str:
    normalized = (units or "").lower()
    if normalized in {"imperial", "imperial_mixed", "us"}:
        return (
            "Prefer imperial / US customary units (inches, feet, pounds) where applicable; "
            "include metric in parentheses only when helpful and verified"
        )
    if normalized == "metric":
        return "Prefer metric units where applicable unless the style guide says otherwise"
    return "Follow the client brand rules and style guide for unit preferences"
