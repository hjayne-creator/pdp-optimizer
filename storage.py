"""Persistence for API keys (env / secrets), optimization reports, and brand packs.

Reports and user brand packs use Neon Postgres when a connection URL is configured
(Streamlit secrets / env). Otherwise they fall back to local JSON files.
Git-seeded packs under clients/ are separate; see clients.py.
"""

from __future__ import annotations

import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

DATA_DIR = Path(__file__).resolve().parent / "data"
REPORTS_DIR = DATA_DIR / "reports"
BRAND_PACKS_DIR = DATA_DIR / "brand_packs"

KEY_FIELDS = ("openai", "anthropic", "google")

# Env var names checked in order for each provider.
ENV_KEY_MAP: dict[str, tuple[str, ...]] = {
    "openai": ("OPENAI_API_KEY",),
    "anthropic": ("ANTHROPIC_API_KEY",),
    "google": ("GOOGLE_API_KEY", "GOOGLE_AI_API_KEY", "GEMINI_API_KEY"),
}

_SCHEMA_READY = False

_CREATE_REPORTS_SQL = """
CREATE TABLE IF NOT EXISTS reports (
  id TEXT PRIMARY KEY,
  created_at TIMESTAMPTZ NOT NULL,
  subject_url TEXT NOT NULL,
  provider TEXT,
  model TEXT,
  client_id TEXT,
  style_guide_note TEXT,
  copy_retention TEXT DEFAULT 'retain',
  selected_sections JSONB,
  title TEXT,
  result_text TEXT NOT NULL,
  usage JSONB NOT NULL DEFAULT '{}'::jsonb
);
"""

_MIGRATE_REPORTS_SQL = """
ALTER TABLE reports
  ADD COLUMN IF NOT EXISTS copy_retention TEXT DEFAULT 'retain',
  ADD COLUMN IF NOT EXISTS selected_sections JSONB,
  ADD COLUMN IF NOT EXISTS client_id TEXT;
"""

_CREATE_BRAND_PACKS_SQL = """
CREATE TABLE IF NOT EXISTS brand_packs (
  id TEXT PRIMARY KEY,
  display_name TEXT NOT NULL,
  locale TEXT NOT NULL DEFAULT 'en-US',
  units TEXT NOT NULL DEFAULT 'metric',
  site_domain TEXT NOT NULL DEFAULT '',
  blacklist JSONB NOT NULL DEFAULT '[]'::jsonb,
  example_pdp TEXT NOT NULL DEFAULT '',
  brand_rules TEXT NOT NULL DEFAULT '',
  style_guide TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT 'generated',
  status TEXT NOT NULL DEFAULT 'draft',
  source_url TEXT,
  created_at TIMESTAMPTZ NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL
);
"""


def _ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    BRAND_PACKS_DIR.mkdir(parents=True, exist_ok=True)


def _from_env(field: str) -> str:
    for name in ENV_KEY_MAP.get(field, ()):
        value = (os.environ.get(name) or "").strip()
        if value:
            return value
    return ""


def _from_secrets(field: str) -> str:
    """Read from Streamlit secrets when available (e.g. Streamlit Community Cloud)."""
    try:
        import streamlit as st

        secrets = st.secrets
    except Exception:
        return ""

    for name in ENV_KEY_MAP.get(field, ()):
        try:
            value = str(secrets.get(name, "") or "").strip()
        except Exception:
            value = ""
        if value:
            return value

    try:
        nested = secrets.get("api_keys", {})
        value = str(nested.get(field, "") or "").strip()
        if value:
            return value
    except Exception:
        pass

    try:
        value = str(secrets.get(field, "") or "").strip()
        if value:
            return value
    except Exception:
        pass

    return ""


def load_api_keys() -> dict[str, str]:
    """Load keys with precedence: environment variables → Streamlit secrets."""
    return {
        k: (_from_env(k) or _from_secrets(k) or "")
        for k in KEY_FIELDS
    }


def _slug_from_url(url: str) -> str:
    host = urlparse(url).netloc or "report"
    path = urlparse(url).path.strip("/").replace("/", "-")
    base = f"{host}-{path}" if path else host
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", base).strip("-").lower()
    return (slug or "report")[:60]


def _database_url() -> str:
    for name in ("DATABASE_URL", "NEON_DATABASE_URL"):
        value = (os.environ.get(name) or "").strip()
        if value:
            return value

    try:
        import streamlit as st

        secrets = st.secrets
    except Exception:
        return ""

    try:
        nested = secrets.get("connections", {}).get("neon", {})
        value = str(nested.get("url", "") or "").strip()
        if value:
            return value
    except Exception:
        pass

    for name in ("DATABASE_URL", "NEON_DATABASE_URL"):
        try:
            value = str(secrets.get(name, "") or "").strip()
        except Exception:
            value = ""
        if value:
            return value

    return ""


def _use_neon() -> bool:
    return bool(_database_url())


def _connect():
    import psycopg2

    return psycopg2.connect(_database_url())


def _ensure_schema() -> None:
    global _SCHEMA_READY
    if _SCHEMA_READY:
        return
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(_CREATE_REPORTS_SQL)
            cur.execute(_MIGRATE_REPORTS_SQL)
            cur.execute(_CREATE_BRAND_PACKS_SQL)
        conn.commit()
    _SCHEMA_READY = True


def _created_at_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    return str(value)


def _usage_dict(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def _sections_dict(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None
    return None


def _list_item_from_row(row: dict[str, Any]) -> dict[str, Any]:
    usage = _usage_dict(row.get("usage"))
    return {
        "id": row.get("id", ""),
        "created_at": _created_at_str(row.get("created_at")),
        "subject_url": row.get("subject_url", ""),
        "provider": row.get("provider", ""),
        "model": row.get("model", ""),
        "title": row.get("title", ""),
        "client_id": row.get("client_id") or "",
        "style_guide_note": row.get("style_guide_note", ""),
        "copy_retention": row.get("copy_retention") or "retain",
        "cost_usd": usage.get("cost_usd"),
    }


def _save_report_neon(report: dict[str, Any]) -> None:
    from psycopg2.extras import Json

    _ensure_schema()
    selected_sections = report.get("selected_sections")
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO reports (
                  id, created_at, subject_url, provider, model, client_id,
                  style_guide_note, copy_retention, selected_sections, title, result_text, usage
                ) VALUES (
                  %(id)s, %(created_at)s, %(subject_url)s, %(provider)s, %(model)s, %(client_id)s,
                  %(style_guide_note)s, %(copy_retention)s, %(selected_sections)s, %(title)s, %(result_text)s, %(usage)s
                )
                """,
                {
                    **report,
                    "copy_retention": report.get("copy_retention") or "retain",
                    "selected_sections": Json(selected_sections) if selected_sections is not None else None,
                    "usage": Json(report.get("usage") or {}),
                },
            )
        conn.commit()


def _list_reports_neon() -> list[dict[str, Any]]:
    _ensure_schema()
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, created_at, subject_url, provider, model, client_id,
                       title, style_guide_note, copy_retention, usage
                FROM reports
                ORDER BY created_at DESC
                """
            )
            cols = [d[0] for d in cur.description]
            rows = [dict(zip(cols, row)) for row in cur.fetchall()]
    return [_list_item_from_row(row) for row in rows]


def _load_report_neon(report_id: str) -> dict[str, Any] | None:
    _ensure_schema()
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, created_at, subject_url, provider, model, client_id,
                       style_guide_note, copy_retention, selected_sections, title, result_text, usage
                FROM reports
                WHERE id = %s
                """,
                (report_id,),
            )
            row = cur.fetchone()
            if not row:
                return None
            cols = [d[0] for d in cur.description]
    data = dict(zip(cols, row))
    return {
        "id": data.get("id", ""),
        "created_at": _created_at_str(data.get("created_at")),
        "subject_url": data.get("subject_url", ""),
        "provider": data.get("provider", ""),
        "model": data.get("model", ""),
        "client_id": data.get("client_id") or "",
        "style_guide_note": data.get("style_guide_note", ""),
        "copy_retention": data.get("copy_retention") or "retain",
        "selected_sections": _sections_dict(data.get("selected_sections")),
        "title": data.get("title", ""),
        "result_text": data.get("result_text", ""),
        "usage": _usage_dict(data.get("usage")),
    }


def _delete_report_neon(report_id: str) -> bool:
    _ensure_schema()
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM reports WHERE id = %s", (report_id,))
            deleted = cur.rowcount > 0
        conn.commit()
    return deleted


def _save_report_local(report: dict[str, Any]) -> None:
    _ensure_dirs()
    path = REPORTS_DIR / f"{report['id']}.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")


def _list_reports_local() -> list[dict[str, Any]]:
    _ensure_dirs()
    reports: list[dict[str, Any]] = []
    for path in REPORTS_DIR.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        item = _list_item_from_row(data)
        item["path"] = str(path)
        if not item["id"]:
            item["id"] = path.stem
        if not item["title"]:
            item["title"] = path.stem
        reports.append(item)
    reports.sort(key=lambda r: r.get("created_at", ""), reverse=True)
    return reports


def _load_report_local(report_id: str) -> dict[str, Any] | None:
    _ensure_dirs()
    path = REPORTS_DIR / f"{report_id}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def _delete_report_local(report_id: str) -> bool:
    path = REPORTS_DIR / f"{report_id}.json"
    if not path.exists():
        return False
    path.unlink()
    return True


def save_report(
    *,
    subject_url: str,
    provider: str,
    model: str,
    result_text: str,
    client_id: str = "",
    style_guide_note: str = "",
    copy_retention: str = "retain",
    selected_sections: dict[str, Any] | None = None,
    usage: dict[str, Any] | None = None,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    report_id = f"{now.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}"
    report = {
        "id": report_id,
        "created_at": now.isoformat(),
        "subject_url": subject_url,
        "provider": provider,
        "model": model,
        "client_id": client_id or "",
        "style_guide_note": style_guide_note,
        "copy_retention": copy_retention or "retain",
        "selected_sections": selected_sections,
        "title": _slug_from_url(subject_url),
        "result_text": result_text,
        "usage": usage or {},
    }
    if _use_neon():
        _save_report_neon(report)
    else:
        _save_report_local(report)
    return report


def list_reports() -> list[dict[str, Any]]:
    if _use_neon():
        return _list_reports_neon()
    return _list_reports_local()


def load_report(report_id: str) -> dict[str, Any] | None:
    if _use_neon():
        return _load_report_neon(report_id)
    return _load_report_local(report_id)


def delete_report(report_id: str) -> bool:
    if _use_neon():
        return _delete_report_neon(report_id)
    return _delete_report_local(report_id)


# --- Brand packs (user-created; env-local store, separate from git clients/) ---


def _json_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            return []
    return []


def _normalize_brand_pack(data: dict[str, Any]) -> dict[str, Any]:
    pack_id = str(data.get("id") or "").strip()
    status = str(data.get("status") or "draft").strip().lower()
    if status not in {"draft", "active"}:
        status = "draft"
    source = str(data.get("source") or "generated").strip().lower()
    if source not in {"generated", "manual"}:
        source = "generated"
    return {
        "id": pack_id,
        "display_name": str(data.get("display_name") or pack_id),
        "locale": str(data.get("locale") or "en-US"),
        "units": str(data.get("units") or "metric"),
        "site_domain": str(data.get("site_domain") or ""),
        "blacklist": [str(x) for x in _json_list(data.get("blacklist"))],
        "example_pdp": str(data.get("example_pdp") or ""),
        "brand_rules": str(data.get("brand_rules") or ""),
        "style_guide": str(data.get("style_guide") or ""),
        "source": source,
        "status": status,
        "source_url": str(data.get("source_url") or ""),
        "created_at": _created_at_str(data.get("created_at")),
        "updated_at": _created_at_str(data.get("updated_at")),
    }


def _brand_pack_list_item(pack: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": pack.get("id", ""),
        "display_name": pack.get("display_name", ""),
        "locale": pack.get("locale", ""),
        "units": pack.get("units", ""),
        "site_domain": pack.get("site_domain", ""),
        "status": pack.get("status", "draft"),
        "source": pack.get("source", "generated"),
        "source_url": pack.get("source_url", ""),
        "updated_at": pack.get("updated_at", ""),
        "created_at": pack.get("created_at", ""),
    }


def _save_brand_pack_neon(pack: dict[str, Any]) -> None:
    from psycopg2.extras import Json

    _ensure_schema()
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO brand_packs (
                  id, display_name, locale, units, site_domain, blacklist,
                  example_pdp, brand_rules, style_guide, source, status,
                  source_url, created_at, updated_at
                ) VALUES (
                  %(id)s, %(display_name)s, %(locale)s, %(units)s, %(site_domain)s, %(blacklist)s,
                  %(example_pdp)s, %(brand_rules)s, %(style_guide)s, %(source)s, %(status)s,
                  %(source_url)s, %(created_at)s, %(updated_at)s
                )
                ON CONFLICT (id) DO UPDATE SET
                  display_name = EXCLUDED.display_name,
                  locale = EXCLUDED.locale,
                  units = EXCLUDED.units,
                  site_domain = EXCLUDED.site_domain,
                  blacklist = EXCLUDED.blacklist,
                  example_pdp = EXCLUDED.example_pdp,
                  brand_rules = EXCLUDED.brand_rules,
                  style_guide = EXCLUDED.style_guide,
                  source = EXCLUDED.source,
                  status = EXCLUDED.status,
                  source_url = EXCLUDED.source_url,
                  updated_at = EXCLUDED.updated_at
                """,
                {
                    **pack,
                    "blacklist": Json(pack.get("blacklist") or []),
                },
            )
        conn.commit()


def _list_brand_packs_neon() -> list[dict[str, Any]]:
    _ensure_schema()
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, display_name, locale, units, site_domain, blacklist,
                       example_pdp, brand_rules, style_guide, source, status,
                       source_url, created_at, updated_at
                FROM brand_packs
                ORDER BY display_name ASC, id ASC
                """
            )
            cols = [d[0] for d in cur.description]
            rows = [dict(zip(cols, row)) for row in cur.fetchall()]
    return [_normalize_brand_pack(row) for row in rows]


def _load_brand_pack_neon(pack_id: str) -> dict[str, Any] | None:
    _ensure_schema()
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, display_name, locale, units, site_domain, blacklist,
                       example_pdp, brand_rules, style_guide, source, status,
                       source_url, created_at, updated_at
                FROM brand_packs
                WHERE id = %s
                """,
                (pack_id,),
            )
            row = cur.fetchone()
            if not row:
                return None
            cols = [d[0] for d in cur.description]
    return _normalize_brand_pack(dict(zip(cols, row)))


def _delete_brand_pack_neon(pack_id: str) -> bool:
    _ensure_schema()
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM brand_packs WHERE id = %s", (pack_id,))
            deleted = cur.rowcount > 0
        conn.commit()
    return deleted


def _save_brand_pack_local(pack: dict[str, Any]) -> None:
    _ensure_dirs()
    path = BRAND_PACKS_DIR / f"{pack['id']}.json"
    path.write_text(json.dumps(pack, indent=2), encoding="utf-8")


def _list_brand_packs_local() -> list[dict[str, Any]]:
    _ensure_dirs()
    packs: list[dict[str, Any]] = []
    for path in BRAND_PACKS_DIR.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if not isinstance(data, dict):
            continue
        if not data.get("id"):
            data["id"] = path.stem
        packs.append(_normalize_brand_pack(data))
    packs.sort(key=lambda p: (p.get("display_name") or "", p.get("id") or ""))
    return packs


def _load_brand_pack_local(pack_id: str) -> dict[str, Any] | None:
    _ensure_dirs()
    path = BRAND_PACKS_DIR / f"{pack_id}.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    if not isinstance(data, dict):
        return None
    if not data.get("id"):
        data["id"] = pack_id
    return _normalize_brand_pack(data)


def _delete_brand_pack_local(pack_id: str) -> bool:
    path = BRAND_PACKS_DIR / f"{pack_id}.json"
    if not path.exists():
        return False
    path.unlink()
    return True


def save_brand_pack(
    *,
    id: str,
    display_name: str,
    brand_rules: str,
    style_guide: str,
    locale: str = "en-US",
    units: str = "metric",
    site_domain: str = "",
    blacklist: list[str] | None = None,
    example_pdp: str = "",
    source: str = "generated",
    status: str = "draft",
    source_url: str = "",
    created_at: str | None = None,
) -> dict[str, Any]:
    """Insert or update a user brand pack in the current environment store."""
    pack_id = (id or "").strip().lower()
    if not pack_id or "/" in pack_id or "\\" in pack_id or ".." in pack_id:
        raise ValueError(f"Invalid brand pack id: {id!r}")
    if not all(c.isalnum() or c in "-_" for c in pack_id):
        raise ValueError(
            f"Invalid brand pack id: {id!r}. Use letters, digits, hyphens, or underscores."
        )

    now = datetime.now(timezone.utc).isoformat()
    existing = load_brand_pack(pack_id)
    pack = _normalize_brand_pack(
        {
            "id": pack_id,
            "display_name": display_name,
            "locale": locale,
            "units": units,
            "site_domain": site_domain,
            "blacklist": blacklist or [],
            "example_pdp": example_pdp,
            "brand_rules": brand_rules,
            "style_guide": style_guide,
            "source": source,
            "status": status,
            "source_url": source_url,
            "created_at": created_at or (existing.get("created_at") if existing else now) or now,
            "updated_at": now,
        }
    )
    if _use_neon():
        _save_brand_pack_neon(pack)
    else:
        _save_brand_pack_local(pack)
    return pack


def list_brand_packs(*, status: str | None = None) -> list[dict[str, Any]]:
    """List user brand packs. Optionally filter by status ('draft' | 'active')."""
    if _use_neon():
        packs = _list_brand_packs_neon()
    else:
        packs = _list_brand_packs_local()
    if status:
        wanted = status.strip().lower()
        packs = [p for p in packs if p.get("status") == wanted]
    return [_brand_pack_list_item(p) for p in packs]


def load_brand_pack(pack_id: str) -> dict[str, Any] | None:
    if not pack_id:
        return None
    if _use_neon():
        return _load_brand_pack_neon(pack_id)
    return _load_brand_pack_local(pack_id)


def delete_brand_pack(pack_id: str) -> bool:
    """Delete a user brand pack. Never touches git-seeded clients/ packs."""
    if not pack_id:
        return False
    if _use_neon():
        return _delete_brand_pack_neon(pack_id)
    return _delete_brand_pack_local(pack_id)


def brand_pack_id_taken(pack_id: str) -> bool:
    """True if a user pack with this id already exists in the current env store."""
    return load_brand_pack(pack_id) is not None
