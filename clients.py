"""Load light per-client brand packs from clients/<id>/."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

CLIENTS_DIR = Path(__file__).resolve().parent / "clients"

REQUIRED_FILES = ("config.yaml", "brand-rules.md", "style-guide.md")


def _strip_frontmatter(raw: str) -> str:
    text = raw.strip()
    if not text.startswith("---"):
        return text
    parts = text.split("---", 2)
    return parts[2].strip() if len(parts) >= 3 else text


def list_client_ids() -> list[str]:
    if not CLIENTS_DIR.is_dir():
        return []
    ids: list[str] = []
    for path in sorted(CLIENTS_DIR.iterdir()):
        if path.is_dir() and (path / "config.yaml").exists():
            ids.append(path.name)
    return ids


def load_client(client_id: str) -> dict[str, Any]:
    """Return config + brand_rules + style_guide for a client pack.

    Raises FileNotFoundError or ValueError when the pack is incomplete/invalid.
    """
    if not client_id or "/" in client_id or "\\" in client_id or ".." in client_id:
        raise ValueError(f"Invalid client id: {client_id!r}")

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
    }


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
