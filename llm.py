"""Multi-provider LLM helpers for OpenAI, Anthropic, and Google Gemini."""

from __future__ import annotations

from typing import Any

# Prices are USD per 1M tokens (standard / paid tier, short-context where applicable).
# Sources:
# - OpenAI: https://developers.openai.com/api/docs/pricing
# - Anthropic: https://platform.claude.com/docs/en/models/overview
# - Google: https://aistudio.google.com/docs/pricing
# Preferred New Optimization defaults when the matching API key is configured.
DEFAULT_PROVIDER = "Google"
DEFAULT_MODEL = "gemini-4-hydrogen"

MODELS: dict[str, list[dict[str, Any]]] = {
    # Google first so it is the default provider when its key is present.
    "Google": [
        {
            "id": "gemini-4-hydrogen",
            "label": "Gemini 4 Hydrogen",
            "input_per_mtok": 1.50,
            "output_per_mtok": 7.50,
            "notes": "Default model; paid tier; output includes thinking tokens",
        },
        {
            "id": "gemini-4-carbon",
            "label": "Gemini 4 Carbon",
            "input_per_mtok": 2.00,
            "output_per_mtok": 10.00,
            "notes": (
                "Promo through Nov 30, 2026; then $4.00 / $20.00; "
                "output includes thinking tokens"
            ),
        },
        {
            "id": "gemini-4-argon",
            "label": "Gemini 4 Argon",
            "input_per_mtok": 2.00,
            "output_per_mtok": 10.00,
            "notes": (
                "Promo through Nov 30, 2026; then $4.00 / $20.00; "
                "output includes thinking tokens; usually fewer tokens/turn than Carbon"
            ),
        },
        {
            "id": "gemini-3.8-flash",
            "label": "Gemini 3.8 Flash",
            "input_per_mtok": 0.75,
            "output_per_mtok": 3.75,
            "notes": "Promo through Dec 31, 2026; then $1.50 / $7.50",
        },
        {
            "id": "gemini-3.5-flash-lite",
            "label": "Gemini 3.5 Flash-Lite",
            "input_per_mtok": 0.30,
            "output_per_mtok": 2.50,
            "notes": "Paid tier (text/image/video/audio input)",
        },
    ],
    "Anthropic": [
        {
            "id": "claude-sonnet-5-5",
            "label": "Claude Sonnet 5.5",
            "input_per_mtok": 2.00,
            "output_per_mtok": 10.00,
            "notes": "Base token pricing",
        },
        {
            "id": "claude-opus-5-5",
            "label": "Claude Opus 5.5",
            "input_per_mtok": 4.00,
            "output_per_mtok": 20.00,
            "notes": "Base token pricing",
        },
        {
            "id": "claude-haiku-5-5",
            "label": "Claude Haiku 5.5",
            "input_per_mtok": 0.10,
            "output_per_mtok": 0.50,
            "notes": "From $0.10 / $0.50 per MTok (tiered)",
        },
    ],
    "OpenAI": [
        {
            "id": "gpt-6-astra",
            "label": "GPT-6 Astra",
            "input_per_mtok": 10.00,
            "output_per_mtok": 50.00,
            "notes": "Standard short-context (≤272K)",
        },
        {
            "id": "gpt-6.1-sol",
            "label": "GPT-6.1 Sol",
            "input_per_mtok": 2.00,
            "output_per_mtok": 10.00,
            "notes": "Standard short-context (≤272K)",
        },
        {
            "id": "gpt-6.1-terra",
            "label": "GPT-6.1 Terra",
            "input_per_mtok": 1.00,
            "output_per_mtok": 5.00,
            "notes": "Standard short-context (≤272K)",
        },
        {
            "id": "gpt-6-luna",
            "label": "GPT-6 Luna",
            "input_per_mtok": 0.10,
            "output_per_mtok": 0.50,
            "notes": "Standard short-context (≤272K)",
        },
        {
            "id": "gpt-6-sol",
            "label": "GPT-6 Sol",
            "input_per_mtok": 2.00,
            "output_per_mtok": 10.00,
            "notes": "Standard short-context (≤272K)",
        },
        {
            "id": "gpt-5.6-terra",
            "label": "GPT-5.6 Terra",
            "input_per_mtok": 2.00,
            "output_per_mtok": 12.00,
            "notes": "Standard short-context (≤272K)",
        },
        {
            "id": "gpt-5.6-luna",
            "label": "GPT-5.6 Luna",
            "input_per_mtok": 0.20,
            "output_per_mtok": 1.20,
            "notes": "Standard short-context (≤272K)",
        },
    ],
}

PRICING_SOURCES = {
    "OpenAI": "https://developers.openai.com/api/docs/pricing",
    "Anthropic": "https://platform.claude.com/docs/en/models/overview",
    "Google": "https://aistudio.google.com/docs/pricing",
}

PROVIDER_KEY_MAP = {
    "OpenAI": "openai",
    "Anthropic": "anthropic",
    "Google": "google",
}


def model_options(provider: str) -> list[str]:
    return [m["id"] for m in MODELS.get(provider, [])]


def model_labels(provider: str) -> dict[str, str]:
    return {m["id"]: m["label"] for m in MODELS.get(provider, [])}


def get_model(provider: str, model_id: str) -> dict[str, Any] | None:
    for model in MODELS.get(provider, []):
        if model["id"] == model_id:
            return model
    return None


def format_model_option(provider: str, model_id: str) -> str:
    model = get_model(provider, model_id)
    if not model:
        return model_id
    return (
        f"{model['label']}  ·  "
        f"${model['input_per_mtok']:.2f} in / ${model['output_per_mtok']:.2f} out per 1M tok"
    )


def pricing_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for provider, models in MODELS.items():
        for model in models:
            rows.append(
                {
                    "Provider": provider,
                    "Model": model["label"],
                    "API ID": model["id"],
                    "Input $/1M": model["input_per_mtok"],
                    "Output $/1M": model["output_per_mtok"],
                    "Notes": model.get("notes", ""),
                }
            )
    return rows


def estimate_cost(
    *,
    provider: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cached_input_tokens: int = 0,
) -> float | None:
    """Estimate USD cost from token counts using catalog standard/paid rates.

    Cached input tokens are still billed at the full catalog input rate here
    (provider cache discounts vary and are excluded from the estimate).
    """
    info = get_model(provider, model)
    if not info:
        return None
    # cached_input_tokens is accepted for caller symmetry; cache discounts are excluded.
    if cached_input_tokens < 0:
        cached_input_tokens = 0
    return (
        (input_tokens / 1_000_000) * float(info["input_per_mtok"])
        + (output_tokens / 1_000_000) * float(info["output_per_mtok"])
    )


def format_cost(cost: float | None) -> str:
    if cost is None:
        return "n/a"
    if cost < 0.01:
        return f"${cost:.4f}"
    return f"${cost:.3f}"


def generate(
    *,
    provider: str,
    model: str,
    api_key: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.2,
) -> dict[str, Any]:
    """Generate text and return content plus usage/cost metadata."""
    if not api_key:
        raise ValueError(
            f"No API key configured for {provider}. "
            "Set the provider key in environment variables or Streamlit secrets."
        )

    research_note = ""
    if provider == "OpenAI":
        content, usage = _generate_openai(model, api_key, system_prompt, user_prompt, temperature)
    elif provider == "Anthropic":
        content, usage = _generate_anthropic(model, api_key, system_prompt, user_prompt, temperature)
    elif provider == "Google":
        content, usage = _generate_google(model, api_key, system_prompt, user_prompt, temperature)
    else:
        raise ValueError(f"Unsupported provider: {provider}")

    research_note = str(usage.pop("research_note", "") or "")
    input_tokens = int(usage.get("input_tokens") or 0)
    output_tokens = int(usage.get("output_tokens") or 0)
    cached_input_tokens = int(usage.get("cached_input_tokens") or 0)
    cost = estimate_cost(
        provider=provider,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_input_tokens=cached_input_tokens,
    )
    pricing_note = (
        "Estimated from standard/paid catalog rates; excludes cache discounts "
        "and long-context surcharges."
    )
    if cached_input_tokens:
        pricing_note += (
            f" Includes {cached_input_tokens:,} cached input tokens billed at full input rate "
            "(actual cache discount not applied)."
        )
    return {
        "content": content,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": int(usage.get("total_tokens") or (input_tokens + output_tokens)),
        "cached_input_tokens": cached_input_tokens,
        "cost_usd": cost,
        "pricing_note": pricing_note,
        "research_note": research_note,
    }


def _openai_supports_temperature(model: str) -> bool:
    """Newer GPT-5+/GPT-6 and o-series models only accept the default temperature."""
    blocked_prefixes = ("o1", "o3", "o4", "gpt-5", "gpt-6")
    return not model.startswith(blocked_prefixes)


def _openai_is_fatal_error(exc: BaseException) -> bool:
    """True for auth, billing, rate-limit, and not-found errors that must not be swallowed."""
    try:
        from openai import (
            APIStatusError,
            AuthenticationError,
            NotFoundError,
            PermissionDeniedError,
            RateLimitError,
        )

        if isinstance(
            exc,
            (AuthenticationError, PermissionDeniedError, RateLimitError, NotFoundError),
        ):
            return True
        if isinstance(exc, APIStatusError):
            status = getattr(exc, "status_code", None)
            if status in {401, 403, 404, 429}:
                return True
            # 400 with clear model/param issues should surface, not silently fall back.
            if status == 400:
                message = str(exc).lower()
                if any(
                    token in message
                    for token in ("invalid_api_key", "incorrect api key", "model", "does not exist")
                ):
                    return True
    except ImportError:
        pass

    message = str(exc).lower()
    return any(
        token in message
        for token in (
            "invalid_api_key",
            "incorrect api key",
            "authentication",
            "unauthorized",
            "permission",
            "insufficient_quota",
            "rate limit",
            "model_not_found",
            "does not exist",
        )
    )


def _openai_is_web_search_unavailable(exc: BaseException) -> bool:
    """True when Responses/web_search tooling is unavailable for this account/model."""
    message = str(exc).lower()
    needles = (
        "web_search",
        "web search",
        "tools are not supported",
        "tool type",
        "unsupported tool",
        "not supported",
        "unknown tool",
        "responses",
    )
    return any(token in message for token in needles)


def _generate_openai(
    model: str,
    api_key: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
) -> tuple[str, dict[str, Any]]:
    from openai import OpenAI

    client = OpenAI(api_key=api_key)
    research_note = ""

    # Prefer Responses API with web_search so the model can research live pages.
    try:
        response = client.responses.create(
            model=model,
            instructions=system_prompt,
            input=user_prompt,
            tools=[{"type": "web_search"}],
            include=["web_search_call.action.sources"],
        )
        content = (getattr(response, "output_text", None) or "").strip()
        if not content:
            raise RuntimeError("OpenAI Responses API returned an empty response.")

        usage = getattr(response, "usage", None)
        input_tokens = int(getattr(usage, "input_tokens", 0) or 0) if usage else 0
        output_tokens = int(getattr(usage, "output_tokens", 0) or 0) if usage else 0
        total_tokens = int(getattr(usage, "total_tokens", 0) or (input_tokens + output_tokens)) if usage else 0
        cached = 0
        details = getattr(usage, "input_tokens_details", None) if usage else None
        if details is not None:
            cached = int(getattr(details, "cached_tokens", 0) or 0)
        return content, {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
            "cached_input_tokens": cached,
            "research_note": research_note,
        }
    except Exception as exc:
        if _openai_is_fatal_error(exc):
            raise
        if not _openai_is_web_search_unavailable(exc):
            # Unexpected Responses failure: still fall back, but tell the caller.
            research_note = (
                "OpenAI Responses/web_search failed; continued with Chat Completions "
                f"(no live web search). Detail: {exc}"
            )
        else:
            research_note = (
                "OpenAI web_search unavailable for this model/account; "
                "continued with Chat Completions (no live web search)."
            )

    kwargs: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if _openai_supports_temperature(model):
        kwargs["temperature"] = temperature

    response = client.chat.completions.create(**kwargs)
    content = response.choices[0].message.content
    if not content:
        raise RuntimeError("OpenAI returned an empty response.")

    usage = response.usage
    input_tokens = int(getattr(usage, "prompt_tokens", 0) or 0) if usage else 0
    output_tokens = int(getattr(usage, "completion_tokens", 0) or 0) if usage else 0
    total_tokens = int(getattr(usage, "total_tokens", 0) or (input_tokens + output_tokens)) if usage else 0
    cached = 0
    details = getattr(usage, "prompt_tokens_details", None) if usage else None
    if details is not None:
        cached = int(getattr(details, "cached_tokens", 0) or 0)
    return content, {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "cached_input_tokens": cached,
        "research_note": research_note,
    }


def _anthropic_text_blocks(content: Any) -> list[str]:
    parts: list[str] = []
    for block in content or []:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    return parts


def _generate_anthropic(
    model: str,
    api_key: str,
    system_prompt: str,
    user_prompt: str,
    _temperature: float,
) -> tuple[str, dict[str, Any]]:
    """Call Anthropic Messages API. Sampling params are intentionally unused:
    SDK 1+/API 2026-10-21 removed temperature/top_p/top_k from create().

    Web search runs in a server-side loop that can return stop_reason=pause_turn
    before the final report is written; continue those turns until completion.
    """
    import anthropic

    client = anthropic.Anthropic(api_key=api_key)
    tools: list[dict[str, Any]] | None = [
        {
            "type": "web_search_20250305",
            "name": "web_search",
            "max_uses": 12,
        }
    ]
    messages: list[dict[str, Any]] = [{"role": "user", "content": user_prompt}]
    text_parts: list[str] = []
    input_tokens = 0
    output_tokens = 0
    cached = 0
    max_rounds = 10
    used_tools = True

    for round_idx in range(max_rounds):
        kwargs: dict[str, Any] = {
            "model": model,
            "max_tokens": 16384,
            "system": system_prompt,
            "messages": messages,
        }
        if tools is not None:
            kwargs["tools"] = tools

        try:
            response = client.messages.create(**kwargs)
        except Exception:
            if tools is None or round_idx > 0:
                raise
            # First-call tool setup can fail on some accounts/SDK combos.
            tools = None
            used_tools = False
            response = client.messages.create(
                model=model,
                max_tokens=16384,
                system=system_prompt,
                messages=messages,
            )

        usage = getattr(response, "usage", None)
        if usage is not None:
            input_tokens += int(getattr(usage, "input_tokens", 0) or 0)
            output_tokens += int(getattr(usage, "output_tokens", 0) or 0)
            cached += int(getattr(usage, "cache_read_input_tokens", 0) or 0)

        text_parts.extend(_anthropic_text_blocks(response.content))
        stop_reason = getattr(response, "stop_reason", None)

        if stop_reason == "pause_turn" and used_tools:
            # Server-tool loop paused; send assistant content back unchanged.
            messages.append({"role": "assistant", "content": response.content})
            continue

        if stop_reason == "max_tokens":
            messages.append({"role": "assistant", "content": response.content})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "Continue exactly where you left off. "
                        "Finish the full deliverable with all required sections."
                    ),
                }
            )
            continue

        break
    else:
        raise RuntimeError(
            "Anthropic hit the continuation limit before finishing the report. "
            "Try again, or temporarily reduce web-search scope."
        )

    content = "\n".join(text_parts).strip()
    if not content:
        raise RuntimeError("Anthropic returned an empty response.")
    if len(content) < 500 and "##" not in content:
        raise RuntimeError(
            "Anthropic stopped before producing a full report "
            f"(stop_reason={getattr(response, 'stop_reason', None)!r}, "
            f"{len(content)} chars). Try running again."
        )

    return content, {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
        "cached_input_tokens": cached,
        "research_note": "",
    }


def _extract_gemini_text(response: Any) -> str:
    """Pull visible text parts from a Gemini response, skipping thought-only parts."""
    texts: list[str] = []
    for candidate in getattr(response, "candidates", None) or []:
        content = getattr(candidate, "content", None)
        for part in getattr(content, "parts", None) or []:
            if getattr(part, "thought", False):
                continue
            text = getattr(part, "text", None)
            if text:
                texts.append(text)
    if texts:
        return "\n".join(texts).strip()
    try:
        return (getattr(response, "text", None) or "").strip()
    except Exception:
        return ""


def _gemini_empty_detail(response: Any) -> str:
    """Build a short diagnostic when Gemini returns no visible text."""
    details: list[str] = []
    prompt_feedback = getattr(response, "prompt_feedback", None)
    if prompt_feedback is not None:
        block = getattr(prompt_feedback, "block_reason", None)
        if block:
            details.append(f"prompt_block={block}")
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        details.append("no candidates")
    for idx, candidate in enumerate(candidates):
        finish = getattr(candidate, "finish_reason", None)
        if finish:
            details.append(f"candidate[{idx}].finish_reason={finish}")
        finish_message = getattr(candidate, "finish_message", None)
        if finish_message:
            details.append(f"candidate[{idx}].finish_message={finish_message}")
        grounding = getattr(candidate, "grounding_metadata", None)
        if grounding is not None:
            queries = getattr(grounding, "web_search_queries", None) or []
            chunks = getattr(grounding, "grounding_chunks", None) or []
            if queries:
                details.append(f"search_queries={len(queries)}")
            details.append(f"grounding_chunks={len(chunks)}")
    meta = getattr(response, "usage_metadata", None)
    if meta is not None:
        details.append(
            "tokens="
            f"prompt:{getattr(meta, 'prompt_token_count', 0) or 0}/"
            f"candidates:{getattr(meta, 'candidates_token_count', 0) or 0}/"
            f"thoughts:{getattr(meta, 'thoughts_token_count', 0) or 0}"
        )
    return "; ".join(details) if details else "no additional diagnostics"


def _generate_google(
    model: str,
    api_key: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
) -> tuple[str, dict[str, Any]]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)

    def _call(*, use_search: bool) -> Any:
        config_kwargs: dict[str, Any] = {
            "system_instruction": system_prompt,
            "temperature": temperature,
        }
        if use_search:
            config_kwargs["tools"] = [types.Tool(google_search=types.GoogleSearch())]
        return client.models.generate_content(
            model=model,
            contents=user_prompt,
            config=types.GenerateContentConfig(**config_kwargs),
        )

    response = None
    content = ""
    research_note = ""
    used_search = False
    # Search grounding can "succeed" with finish_reason=STOP and empty text.
    # Retry without tools when that happens (common on hosted Streamlit).
    try:
        response = _call(use_search=True)
        content = _extract_gemini_text(response)
        if content:
            used_search = True
        else:
            research_note = (
                "Google Search grounding returned no visible text; "
                "continued without grounding. "
                f"Diagnostics: {_gemini_empty_detail(response)}"
            )
    except Exception as exc:
        response = None
        content = ""
        research_note = (
            "Google Search grounding unavailable; continued without grounding. "
            f"Detail: {exc}"
        )

    if not content:
        response = _call(use_search=False)
        content = _extract_gemini_text(response)
        if not research_note:
            research_note = (
                "Google Search grounding unavailable; continued without grounding."
            )

    if not content:
        raise RuntimeError(
            "Gemini returned an empty response. "
            f"Diagnostics: {_gemini_empty_detail(response)}"
        )

    meta = getattr(response, "usage_metadata", None)
    input_tokens = int(getattr(meta, "prompt_token_count", 0) or 0) if meta else 0
    # candidates + thoughts count as billable output for Gemini paid pricing notes
    output_tokens = int(getattr(meta, "candidates_token_count", 0) or 0) if meta else 0
    thoughts = int(getattr(meta, "thoughts_token_count", 0) or 0) if meta else 0
    output_tokens += thoughts
    total_tokens = int(getattr(meta, "total_token_count", 0) or (input_tokens + output_tokens)) if meta else 0
    cached = int(getattr(meta, "cached_content_token_count", 0) or 0) if meta else 0
    return content, {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "cached_input_tokens": cached,
        "research_note": "" if used_search else research_note,
    }
