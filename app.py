import re
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st

from clients import (
    list_client_ids,
    load_client,
    locale_tone_label,
    units_preference_label,
)
from llm import (
    DEFAULT_MODEL,
    DEFAULT_PROVIDER,
    MODELS,
    PRICING_SOURCES,
    PROVIDER_KEY_MAP,
    format_cost,
    format_model_option,
    generate,
    get_model,
    model_options,
    pricing_rows,
)
from storage import (
    delete_report,
    list_reports,
    load_api_keys,
    load_report,
    save_api_keys,
    save_report,
)

SKILL_PATH = Path(__file__).resolve().parent / "SKILL.md"
PACIFIC = ZoneInfo("America/Los_Angeles")
DEFAULT_CLIENT_ID = "sgs"


def format_created_at(value: str) -> str:
    """Format a stored UTC ISO timestamp for display in Pacific time."""
    if not value:
        return ""
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return value
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(PACIFIC).strftime("%Y-%m-%d %H:%M:%S %Z")


COPY_RETENTION_MODES = {
    "retain": {
        "label": "Retain & light-edit (recommended)",
        "short": "Retain & light-edit",
        "help": (
            "Keep accurate, useful subject-page overview and feature copy. "
            "Light-edit only (spelling, units, client locale/voice, fluff removal). "
            "Expand only for validated gaps — do not wholesale-rewrite good copy."
        ),
        "instruction": (
            "Follow the skill **Copy retention** rules strictly:\n"
            "- Prefer retaining accurate, useful subject-page copy over rewriting it.\n"
            "- **Retain** useful overview prose and feature bullets from the subject catalog when "
            "they are product-specific and verified.\n"
            "- **Light-edit only** where needed: spelling, units, locale/voice from the client "
            "brand rules and style guide, and removal of fluff or unsupported claims.\n"
            "- **Expand** only for validated gaps and clearer feature-to-benefit wording; "
            "do not wholesale-rewrite good copy."
        ),
    },
    "medium": {
        "label": "Medium",
        "short": "Medium",
        "help": (
            "Keep strong verified subject-page facts and the best product-specific bullets. "
            "Rewrite overview for flow and clarity; moderately reshape features into clearer "
            "feature-to-benefit wording. Expand for validated gaps."
        ),
        "instruction": (
            "The user selected **Medium** copy retention — a balanced approach between retain "
            "and full rewrite:\n"
            "- **Keep** verified product facts, identifiers, specifications, and strong "
            "product-specific subject-page bullets that already work well.\n"
            "- **Rewrite** overview prose as needed for clearer structure, flow, and buyer "
            "confidence — do not feel obliged to preserve weak or fluffy paragraphs.\n"
            "- **Moderately reshape** feature bullets into clearer feature-to-benefit wording; "
            "merge duplicates and drop fluff, but do not invent claims.\n"
            "- **Expand** for validated gaps where they help the buyer decide.\n"
            "- Still apply the style guide if provided; still verify every claim.\n"
            "- In the Research Summary, note that Medium copy retention mode was used."
        ),
    },
    "rewrite": {
        "label": "Full rewrite",
        "short": "Full rewrite",
        "help": (
            "Rewrite overview and features for clarity and buyer confidence. "
            "Still verify every claim; do not invent specs. Style guide (if provided) still applies."
        ),
        "instruction": (
            "The user selected **Full rewrite**. Override the skill default Copy retention preference:\n"
            "- You may wholesale-rewrite overview prose and feature bullets for clarity, structure, "
            "and buyer confidence.\n"
            "- Still preserve verified product facts, identifiers, and specifications — do not invent "
            "or change technical values.\n"
            "- Still remove fluff and unsupported claims; still apply the style guide if provided.\n"
            "- Expand with validated gaps and clearer feature-to-benefit wording where useful.\n"
            "- In the Research Summary, note that Full rewrite mode was used."
        ),
    },
}


REPORT_SECTIONS: list[dict] = [
    {
        "key": "issues",
        "heading": "Issues to fix (Page Defects)",
        "label": "Issues to fix (Page Defects)",
        "required": False,
    },
    {
        "key": "research_summary",
        "heading": "Research Summary",
        "label": "Research Summary",
        "required": False,
    },
    {
        "key": "gap_validation",
        "heading": "Gap Validation Table",
        "label": "Gap Validation Table",
        "required": False,
    },
    {
        "key": "excluded_gaps",
        "heading": "Excluded Content Gaps",
        "label": "Excluded Content Gaps",
        "required": False,
    },
    {
        "key": "wysiwyg",
        "heading": "Final WYSIWYG PDP Copy",
        "label": "Final WYSIWYG PDP Copy",
        "required": True,
    },
    {
        "key": "html",
        "heading": "HTML PDP Copy",
        "label": "HTML PDP Copy",
        "required": False,
    },
    {
        "key": "jsonld",
        "heading": "JSON-LD Schema",
        "label": "JSON-LD Schema",
        "required": False,
    },
    {
        "key": "sources",
        "heading": "Sources",
        "label": "Sources",
        "required": False,
    },
]

COPY_SECTIONS: list[dict] = [
    {"key": "overview", "label": "Overview", "prompt_label": "Overview", "required": True},
    {"key": "features", "label": "Features", "prompt_label": "Features", "required": False},
    {
        "key": "compatibility",
        "label": "Compatibility and selection guidance",
        "prompt_label": "Compatibility and selection guidance",
        "required": False,
    },
    {
        "key": "how_it_compares",
        "label": "How it compares",
        "prompt_label": "How it compares (only when criteria are met)",
        "required": False,
    },
    {
        "key": "specs",
        "label": "Technical specifications",
        "prompt_label": "Technical specifications",
        "required": False,
    },
    {
        "key": "faqs",
        "label": "FAQs / Customer questions",
        "prompt_label": "Customer questions / FAQs",
        "required": False,
    },
]

DEFAULT_REPORT_KEYS = [s["key"] for s in REPORT_SECTIONS]
DEFAULT_COPY_KEYS = [s["key"] for s in COPY_SECTIONS]
RESEARCH_SECTION_KEYS = {"issues", "research_summary", "gap_validation", "excluded_gaps", "sources"}


def _normalize_selected_sections(
    report_keys: list[str] | None,
    copy_keys: list[str] | None,
) -> tuple[list[str], list[str]]:
    valid_report = [s["key"] for s in REPORT_SECTIONS]
    valid_copy = [s["key"] for s in COPY_SECTIONS]

    r_keys = [k for k in valid_report if k in (report_keys or valid_report)]
    if "wysiwyg" not in r_keys:
        r_keys.append("wysiwyg")
        r_keys = [k for k in valid_report if k in r_keys]

    c_keys = [k for k in valid_copy if k in (copy_keys or valid_copy)]
    if "overview" not in c_keys:
        c_keys.insert(0, "overview")
        c_keys = [k for k in valid_copy if k in c_keys]

    return r_keys, c_keys


def build_delivery_instructions(
    copy_retention: str = "retain",
    report_keys: list[str] | None = None,
    copy_keys: list[str] | None = None,
    locale_tone: str = "clear professional ecommerce tone",
) -> str:
    """Build dynamic Streamlit delivery instructions for the selected sections."""
    r_keys, c_keys = _normalize_selected_sections(report_keys, copy_keys)
    r_set = set(r_keys)
    c_set = set(c_keys)

    selected_report_items = [s for s in REPORT_SECTIONS if s["key"] in r_set]
    omitted_report_items = [s for s in REPORT_SECTIONS if s["key"] not in r_set]
    selected_copy_items = [s for s in COPY_SECTIONS if s["key"] in c_set]
    omitted_copy_items = [s for s in COPY_SECTIONS if s["key"] not in c_set]

    headings_block = "\n".join(
        f"## {i}. {s['heading']}" for i, s in enumerate(selected_report_items, start=1)
    )

    parts: list[str] = [
        "## Streamlit delivery format\n\n"
        "Follow the skill above. Return ONLY the requested report sections below using these exact markdown headings, in order:\n\n"
        f"{headings_block}"
    ]

    if omitted_report_items:
        omitted_names = ", ".join(s["heading"] for s in omitted_report_items)
        parts.append(
            f"Omit these sections completely (do not generate them or their headings): {omitted_names}."
        )

    if "how_it_compares" in c_set:
        mirror_note = " (and mirrored in HTML)" if "html" in r_set else ""
        summary_note = (
            "\n- In the Research Summary, explicitly state either:\n"
            "  - that How it compares was included (list the alternatives), or\n"
            "  - that it was omitted and why (e.g. fewer than three verified alternatives)."
            if "research_summary" in r_set
            else ""
        )
        parts.append(
            "### How it compares (important, but not always required)\n\n"
            "Research alternative products separately from exact-match competitor PDPs (skill section 3b).\n\n"
            f"- Include a **How it compares** section inside the Final WYSIWYG PDP Copy{mirror_note} only when research finds at least three suitable alternative products with enough verified, comparable specifications.\n"
            "- Use a concise markdown/HTML table comparing the subject product with 3–5 alternatives on buyer-relevant, verified attributes only.\n"
            "- If fewer than three suitable alternatives are found, omit **How it compares** entirely. Do not invent alternatives or fill empty cells."
            f"{summary_note}"
        )
    else:
        parts.append(
            "### How it compares (omitted for this run)\n\n"
            "Do NOT research alternative products and do NOT include a **How it compares** section."
        )

    copy_targets = (
        "**Final WYSIWYG PDP Copy** and **HTML PDP Copy**"
        if "html" in r_set
        else "**Final WYSIWYG PDP Copy**"
    )
    parts.append(
        "### Customer style guide (writing phase)\n\n"
        "When a Customer Style Guide is provided in the user message:\n\n"
        "- Read it before drafting and treat it as authoritative for voice, tone, terminology, structure, section naming, and presentation constraints.\n"
        f"- Apply it throughout {copy_targets}.\n"
        "- If the style guide conflicts with the default visible-copy structure above, follow the style guide"
        + (" and note the deviation in the Research Summary." if "research_summary" in r_set else ".")
        + f"\n- Do not invent style rules that are not in the guide. If no style guide is provided, use {locale_tone}."
    )

    mode = COPY_RETENTION_MODES.get(copy_retention) or COPY_RETENTION_MODES["retain"]
    visible_copy_list = "\n".join(
        f"{i}. {s['prompt_label']}" for i, s in enumerate(selected_copy_items, start=1)
    )
    omitted_copy_note = (
        "\nOmit these visible PDP copy sections completely: "
        + ", ".join(s["label"] for s in omitted_copy_items)
        + "."
        if omitted_copy_items
        else ""
    )
    parts.append(
        "### Copy retention (writing phase)\n\n"
        f"{mode['instruction']}\n\n"
        "Visible WYSIWYG copy structure (omit a section only when it does not apply; style guide may override):\n"
        f"{visible_copy_list}{omitted_copy_note}"
    )

    research_scope = (
        "the subject PDP, manufacturer documentation, competitor PDPs, and alternative products"
        if "how_it_compares" in c_set
        else "the subject PDP, manufacturer documentation, and competitor PDPs"
    )
    parts.append(
        "### Research tooling\n\n"
        f"Use **WebSearch** as the primary research method for {research_scope}. "
        "Do not invent page content from memory when search is available."
        + (" Disclose material search or retrieval limitations in the Research Summary." if "research_summary" in r_set else "")
    )

    return "\n\n".join(parts).strip()


def read_style_guide(uploaded_file) -> tuple[str, str, bool]:
    """Return (content, status_note, ok) from an uploaded style guide file."""
    name = uploaded_file.name
    suffix = Path(name).suffix.lower()
    raw = uploaded_file.read()

    try:
        if suffix in {".txt", ".md"}:
            content = raw.decode("utf-8").strip()
        elif suffix == ".docx":
            from docx import Document

            doc = Document(BytesIO(raw))
            parts: list[str] = []
            for para in doc.paragraphs:
                text = para.text.strip()
                if text:
                    parts.append(text)
            for table in doc.tables:
                for row in table.rows:
                    cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if cells:
                        parts.append(" | ".join(cells))
            content = "\n".join(parts).strip()
        else:
            return (
                "Unsupported style guide format.",
                f"{name} (unsupported type)",
                False,
            )
    except Exception as exc:
        return (
            "Could not parse uploaded style guide.",
            f"{name} (parse failed: {exc})",
            False,
        )

    if not content:
        return (
            "Uploaded style guide was empty after parsing.",
            f"{name} (empty)",
            False,
        )
    return content, name, True


def _add_runs_with_inline_markdown(paragraph, text: str) -> None:
    """Append runs to a paragraph, applying bold for **...** spans."""
    parts = re.split(r"(\*\*[^*]+\*\*)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            run = paragraph.add_run(part[2:-2])
            run.bold = True
        else:
            paragraph.add_run(part)


def markdown_to_docx_bytes(markdown_text: str) -> bytes:
    """Convert markdown (headings, lists, tables, bold) into a .docx byte payload."""
    from docx import Document
    from docx.enum.text import WD_BREAK

    doc = Document()
    lines = markdown_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    i = 0
    n = len(lines)

    def _is_table_separator(row: str) -> bool:
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        if not cells:
            return False
        return all(re.fullmatch(r":?-{3,}:?", c or "") for c in cells)

    def _split_table_row(row: str) -> list[str]:
        return [c.strip() for c in row.strip().strip("|").split("|")]

    def _set_cell_text(cell, text: str, bold: bool = False) -> None:
        cell.text = ""
        para = cell.paragraphs[0]
        if bold:
            clean = re.sub(r"^\*\*(.*)\*\*$", r"\1", text.strip())
            run = para.add_run(clean)
            run.bold = True
        else:
            _add_runs_with_inline_markdown(para, text)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        if stripped in {"---", "***", "___"}:
            p = doc.add_paragraph()
            run = p.add_run()
            run.add_break(WD_BREAK.LINE)
            i += 1
            continue

        heading_match = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if heading_match:
            level = min(len(heading_match.group(1)), 4)
            text = heading_match.group(2).strip()
            p = doc.add_heading("", level=level)
            _add_runs_with_inline_markdown(p, text)
            i += 1
            continue

        # Markdown table block
        if "|" in stripped and i + 1 < n and _is_table_separator(lines[i + 1].strip()):
            header = _split_table_row(stripped)
            i += 2
            rows: list[list[str]] = []
            while i < n and "|" in lines[i].strip() and lines[i].strip():
                if _is_table_separator(lines[i].strip()):
                    i += 1
                    continue
                rows.append(_split_table_row(lines[i].strip()))
                i += 1
            col_count = max(len(header), max((len(r) for r in rows), default=0))
            table = doc.add_table(rows=1 + len(rows), cols=col_count)
            table.style = "Table Grid"
            for col_idx in range(col_count):
                _set_cell_text(
                    table.rows[0].cells[col_idx],
                    header[col_idx] if col_idx < len(header) else "",
                    bold=True,
                )
            for row_idx, row in enumerate(rows):
                for col_idx in range(col_count):
                    _set_cell_text(
                        table.rows[row_idx + 1].cells[col_idx],
                        row[col_idx] if col_idx < len(row) else "",
                    )
            doc.add_paragraph()
            continue

        list_match = re.match(r"^[-*+]\s+(.*)$", stripped)
        if list_match:
            p = doc.add_paragraph(style="List Bullet")
            _add_runs_with_inline_markdown(p, list_match.group(1).strip())
            i += 1
            continue

        ordered_match = re.match(r"^(\d+)[.)]\s+(.*)$", stripped)
        if ordered_match:
            p = doc.add_paragraph(style="List Number")
            _add_runs_with_inline_markdown(p, ordered_match.group(2).strip())
            i += 1
            continue

        p = doc.add_paragraph()
        _add_runs_with_inline_markdown(p, stripped)
        i += 1

    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def load_system_prompt(
    copy_retention: str = "retain",
    report_keys: list[str] | None = None,
    copy_keys: list[str] | None = None,
    brand_rules: str = "",
    locale_tone: str = "clear professional ecommerce tone",
    blacklist: list[str] | None = None,
) -> str:
    """Load SKILL.md + client brand rules as the system prompt, plus delivery format."""
    skill_text = ""
    if SKILL_PATH.exists():
        raw = SKILL_PATH.read_text(encoding="utf-8")
        if raw.startswith("---"):
            parts = raw.split("---", 2)
            skill_text = parts[2].strip() if len(parts) >= 3 else raw.strip()
        else:
            skill_text = raw.strip()
    else:
        skill_text = (
            "You are an expert Ecommerce PDP Optimizer. Research, validate, and improve "
            "ecommerce PDP copy with strict source-authority rules. Never fabricate specs."
        )

    parts = [skill_text]
    if brand_rules.strip():
        parts.append(
            "## Active client brand rules\n\n"
            "These rules override the core skill wherever they conflict "
            "(title formula, locale, section emphasis, comparison policy, claim constraints).\n\n"
            f"{brand_rules.strip()}"
        )
    if blacklist:
        domains = ", ".join(blacklist)
        parts.append(
            "## Local site blacklist\n\n"
            f"Do not open or cite these domains as competitor or research sources: {domains}."
        )

    delivery = build_delivery_instructions(
        copy_retention=copy_retention,
        report_keys=report_keys,
        copy_keys=copy_keys,
        locale_tone=locale_tone,
    )
    parts.append(delivery)
    return "\n\n".join(parts)


def extract_section(text: str, *aliases: str) -> str:
    """Pull a named section from the model report using heading aliases."""
    import re

    if not text:
        return ""

    alias_pattern = "|".join(re.escape(a) for a in aliases)
    start = re.search(
        rf"(?im)^(?:#{{1,3}}\s*|\*\*)?(?:\d+[.)]\s*)?(?:{alias_pattern})\b.*$",
        text,
    )
    if not start:
        return ""

    rest = text[start.end() :]
    end = re.search(
        rf"(?im)^(?:#{{1,3}}\s*|\*\*)?(?:\d+[.)]\s*)?(?:"
        r"Issues to fix|Page Defects|Research Summary|Gap Validation|"
        r"Excluded Content Gaps|Final WYSIWYG|WYSIWYG PDP Copy|"
        r"HTML PDP Copy|JSON-LD Schema|Sources"
        r")\b",
        rest,
    )
    body = rest[: end.start()] if end else rest
    return body.strip()


def strip_code_fence(text: str) -> str:
    """Remove surrounding markdown code fences if present."""
    import re

    if not text:
        return ""
    fenced = re.search(r"```(?:\w+)?\s*\n([\s\S]*?)\n```", text.strip())
    return fenced.group(1).strip() if fenced else text.strip()


def render_run_cost(usage: dict) -> None:
    """Show estimated cost and token usage for a completed run."""
    if not usage:
        return
    cost = usage.get("cost_usd")
    cols = st.columns(4)
    cols[0].metric("Est. cost", format_cost(cost))
    cols[1].metric("Input tokens", f"{int(usage.get('input_tokens') or 0):,}")
    cols[2].metric("Output tokens", f"{int(usage.get('output_tokens') or 0):,}")
    cols[3].metric("Total tokens", f"{int(usage.get('total_tokens') or 0):,}")
    note = usage.get("pricing_note") or ""
    cached = int(usage.get("cached_input_tokens") or 0)
    extras = []
    if cached:
        extras.append(f"Cached input tokens: {cached:,}")
    if note:
        extras.append(note)
    if extras:
        st.caption(" · ".join(extras))


def render_report_tabs(
    full_output: str,
    key_prefix: str = "live",
    selected_sections: dict | None = None,
) -> None:
    report_keys = (
        selected_sections.get("report")
        if isinstance(selected_sections, dict) and selected_sections.get("report")
        else DEFAULT_REPORT_KEYS
    )
    r_set = set(report_keys)

    wysiwyg_copy = extract_section(
        full_output,
        "Final WYSIWYG PDP Copy",
        "WYSIWYG PDP Copy",
        "Final WYSIWYG",
    )
    html_copy = strip_code_fence(
        extract_section(full_output, "HTML PDP Copy", "HTML Copy")
    )
    jsonld_copy = strip_code_fence(
        extract_section(full_output, "JSON-LD Schema", "JSON-LD", "JSON LD Schema")
    )
    research_copy = "\n\n".join(
        part for part in [
            extract_section(full_output, "Issues to fix (Page Defects)", "Issues to fix", "Page Defects"),
            extract_section(full_output, "Research Summary"),
            extract_section(full_output, "Gap Validation Table", "Gap Validation"),
            extract_section(full_output, "Excluded Content Gaps"),
            extract_section(full_output, "Sources"),
        ] if part
    )

    tab_specs: list[tuple[str, str]] = [
        ("full", "📄 Full Report"),
        ("wysiwyg", "📝 WYSIWYG Copy"),
    ]
    if "html" in r_set:
        tab_specs.append(("html", "💻 HTML Code"))
    if "jsonld" in r_set:
        tab_specs.append(("jsonld", "⚡ JSON-LD Schema"))
    if r_set & RESEARCH_SECTION_KEYS:
        tab_specs.append(("research", "🔍 Research & Gaps"))

    tabs = st.tabs([label for _, label in tab_specs])
    tab_map = {key: tab for (key, _), tab in zip(tab_specs, tabs)}

    with tab_map["full"]:
        st.markdown(full_output)
        st.download_button(
            label="Download Full Report (.md)",
            data=full_output,
            file_name="pdp_optimization_report.md",
            mime="text/markdown",
            key=f"{key_prefix}_dl_full",
        )

    with tab_map["wysiwyg"]:
        st.info("Copy-ready WYSIWYG text for your ecommerce platform CMS.")
        display_wysiwyg = wysiwyg_copy or full_output
        if not wysiwyg_copy:
            st.caption("Section heading not found — showing full report rendered as formatted copy.")

        # Keep downloads above the long rendered copy so they stay visible without scrolling.
        docx_bytes = None
        docx_error = None
        try:
            docx_bytes = markdown_to_docx_bytes(display_wysiwyg)
        except Exception as exc:
            docx_error = str(exc)

        dl_docx, dl_md = st.columns(2)
        with dl_docx:
            if docx_bytes is not None:
                st.download_button(
                    label="Download .docx",
                    data=docx_bytes,
                    file_name="pdp_wysiwyg_copy.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    type="primary",
                    width="stretch",
                    key=f"{key_prefix}_dl_wysiwyg_docx",
                )
            else:
                st.error(f"Could not build .docx: {docx_error}")
        with dl_md:
            st.download_button(
                label="Download .md",
                data=display_wysiwyg,
                file_name="pdp_wysiwyg_copy.md",
                mime="text/markdown",
                width="stretch",
                key=f"{key_prefix}_dl_wysiwyg",
            )

        st.markdown(display_wysiwyg)
        with st.expander("Plain text (for CMS paste)"):
            st.text_area(
                "WYSIWYG source",
                value=display_wysiwyg,
                height=300,
                label_visibility="collapsed",
                key=f"{key_prefix}_wysiwyg_src",
            )

    if "html" in tab_map:
        with tab_map["html"]:
            st.info("Semantic clean HTML structure.")
            if html_copy:
                st.code(html_copy, language="html")
                st.download_button(
                    label="Download HTML",
                    data=html_copy,
                    file_name="pdp_copy.html",
                    mime="text/html",
                    key=f"{key_prefix}_dl_html",
                )
            else:
                st.info("Not included or could not locate the HTML PDP Copy section.")

    if "jsonld" in tab_map:
        with tab_map["jsonld"]:
            st.info("Valid schema.org Product JSON-LD block.")
            if jsonld_copy:
                st.code(jsonld_copy, language="json")
                st.download_button(
                    label="Download JSON-LD",
                    data=jsonld_copy,
                    file_name="pdp_schema.json",
                    mime="application/json",
                    key=f"{key_prefix}_dl_jsonld",
                )
            else:
                st.info("Not included or could not locate the JSON-LD Schema section.")

    if "research" in tab_map:
        with tab_map["research"]:
            st.markdown("### Audit, Defect & Gap Validation Breakdown")
            if research_copy:
                st.markdown(research_copy)
            else:
                st.info("Not included or could not locate research sections.")


def page_api_keys() -> None:
    st.header("API Keys")
    st.caption(
        "Precedence: values saved here (local file) → environment variables → Streamlit secrets. "
        "For a shared deploy, set `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, and "
        "`GOOGLE_API_KEY` (or `GEMINI_API_KEY`) in the host env / "
        "Streamlit secrets so every teammate gets them."
    )

    saved = load_api_keys()
    with st.form("api_keys_form"):
        openai_key = st.text_input(
            "OpenAI API Key",
            value=saved.get("openai", ""),
            type="password",
            help="Used for GPT models. Env: OPENAI_API_KEY",
        )
        anthropic_key = st.text_input(
            "Anthropic API Key",
            value=saved.get("anthropic", ""),
            type="password",
            help="Used for Claude models. Env: ANTHROPIC_API_KEY",
        )
        google_key = st.text_input(
            "Google AI API Key",
            value=saved.get("google", ""),
            type="password",
            help="Used for Gemini models. Env: GOOGLE_API_KEY or GEMINI_API_KEY",
        )
        submitted = st.form_submit_button("Save keys", type="primary")

    if submitted:
        save_api_keys({
            "openai": openai_key,
            "anthropic": anthropic_key,
            "google": google_key,
        })
        st.success("API keys saved locally for this machine.")

    status = load_api_keys()
    cols = st.columns(3)
    for col, (label, field) in zip(cols, [
        ("OpenAI", "openai"),
        ("Anthropic", "anthropic"),
        ("Google", "google"),
    ]):
        with col:
            if status.get(field):
                st.success(f"{label}: configured")
            else:
                st.warning(f"{label}: missing")


def _client_labels(client_ids: list[str]) -> dict[str, str]:
    labels: dict[str, str] = {}
    for cid in client_ids:
        try:
            labels[cid] = load_client(cid)["config"]["display_name"]
        except (FileNotFoundError, ValueError, OSError):
            labels[cid] = cid
    return labels


def select_client(help_text: str = "") -> tuple[str, dict] | tuple[None, None]:
    """Shared Client selectbox; selection is kept in session_state['client_id']."""
    client_ids = list_client_ids()
    if not client_ids:
        st.error("No client packs found under `clients/`. Add at least one pack to continue.")
        return None, None

    labels = _client_labels(client_ids)
    if st.session_state.get("client_id") not in client_ids:
        st.session_state["client_id"] = (
            DEFAULT_CLIENT_ID if DEFAULT_CLIENT_ID in client_ids else client_ids[0]
        )
    client_id = st.selectbox(
        "Client",
        options=client_ids,
        format_func=lambda cid: labels.get(cid, cid),
        help=help_text or "Loads brand rules and the default style guide from clients/<id>/.",
        key="client_id",
    )
    try:
        return client_id, load_client(client_id)
    except (FileNotFoundError, ValueError, OSError) as exc:
        st.error(f"Could not load client pack `{client_id}`: {exc}")
        return None, None


def page_brand_pack() -> None:
    st.header("Brand Pack")
    st.caption(
        "Read-only view of the active client pack. Edit files locally under `clients/<id>/` "
        "and redeploy to update production."
    )

    client_id, client_pack = select_client(
        help_text="Choose which client pack to inspect.",
    )
    if not client_id or not client_pack:
        return

    client_cfg = client_pack["config"]
    st.caption(
        f"{client_cfg['display_name']} · locale `{client_cfg['locale']}` · "
        f"units `{client_cfg['units']}`"
        + (f" · `{client_cfg['site_domain']}`" if client_cfg.get("site_domain") else "")
        + f" · `{client_pack['path']}`"
    )

    rules_tab, guide_tab = st.tabs(["Brand Rules", "Style Guide"])
    with rules_tab:
        st.caption(f"`clients/{client_id}/brand-rules.md`")
        content = (client_pack.get("brand_rules") or "").strip()
        if content:
            st.markdown(content)
        else:
            st.info("No brand rules in this pack.")

    with guide_tab:
        st.caption(f"`clients/{client_id}/style-guide.md`")
        content = (client_pack.get("style_guide") or "").strip()
        if content:
            st.markdown(content)
        else:
            st.info("No style guide in this pack.")


def page_new_run() -> None:
    st.header("New Optimization")

    keys = load_api_keys()
    providers = list(MODELS.keys())
    available = [p for p in providers if keys.get(PROVIDER_KEY_MAP[p])]
    if not available:
        st.warning("No API keys configured yet.")
        return

    client_id, client_pack = select_client()
    if not client_id or not client_pack:
        return

    client_cfg = client_pack["config"]
    locale_tone = locale_tone_label(client_cfg["locale"])
    units_pref = units_preference_label(client_cfg["units"])
    st.caption(
        f"{client_cfg['display_name']} · locale `{client_cfg['locale']}` · "
        f"units `{client_cfg['units']}`"
        + (f" · `{client_cfg['site_domain']}`" if client_cfg.get("site_domain") else "")
    )

    col_a, col_b = st.columns(2)
    with col_a:
        provider_index = (
            available.index(DEFAULT_PROVIDER) if DEFAULT_PROVIDER in available else 0
        )
        provider = st.selectbox(
            "Provider",
            options=available,
            index=provider_index,
            help="Only providers with a saved API key are listed. Default: Google.",
        )
    with col_b:
        options = model_options(provider)
        model_index = (
            options.index(DEFAULT_MODEL) if DEFAULT_MODEL in options else 0
        )
        model = st.selectbox(
            "Model",
            options=options,
            index=model_index,
            format_func=lambda m: format_model_option(provider, m),
            help="Default: Gemini 4 Hydrogen when Google is selected.",
        )

    selected = get_model(provider, model)
    if selected:
        st.caption(
            f"Pricing (standard/paid): **${selected['input_per_mtok']:.2f}** input · "
            f"**${selected['output_per_mtok']:.2f}** output per 1M tokens"
            + (f" — {selected['notes']}" if selected.get("notes") else "")
            + f" · [source]({PRICING_SOURCES.get(provider, '#')})"
        )

    url_placeholder = client_cfg.get("example_pdp") or "https://www.example.com/product-page"
    subject_url = st.text_input(
        "Subject PDP URL",
        placeholder=url_placeholder,
        help="The product page you want to audit and optimize.",
    )
    style_guide_file = st.file_uploader(
        "Customer Style Guide (Optional override)",
        type=["txt", "md", "docx"],
        help=(
            "Optional. If omitted, the client pack style guide is used. "
            "An upload replaces the pack style guide for this run only."
        ),
    )
    copy_retention = st.radio(
        "Copy retention",
        options=list(COPY_RETENTION_MODES.keys()),
        format_func=lambda key: COPY_RETENTION_MODES[key]["label"],
        index=0,
        horizontal=True,
        help=COPY_RETENTION_MODES["retain"]["help"],
    )
    st.caption(COPY_RETENTION_MODES[copy_retention]["help"])

    with st.expander("Report sections (uncheck to reduce tokens-lower cost)", expanded=False):
        sec_col_a, sec_col_b = st.columns(2)
        selected_report_keys: list[str] = []
        with sec_col_a:
            st.markdown("**Report deliverables**")
            for item in REPORT_SECTIONS:
                checked = st.checkbox(
                    item["label"],
                    value=True,
                    disabled=item["required"],
                    key=f"report_sec_{item['key']}",
                    help="Required" if item["required"] else None,
                )
                if checked or item["required"]:
                    selected_report_keys.append(item["key"])

        selected_copy_keys: list[str] = []
        with sec_col_b:
            st.markdown("**Visible PDP copy sections**")
            for item in COPY_SECTIONS:
                checked = st.checkbox(
                    item["label"],
                    value=True,
                    disabled=item["required"],
                    key=f"copy_sec_{item['key']}",
                    help="Required" if item["required"] else None,
                )
                if checked or item["required"]:
                    selected_copy_keys.append(item["key"])

    run_button = st.button("🚀 Optimize PDP", type="primary")

    if run_button:
        if not subject_url:
            st.error("Please provide a valid Subject PDP URL.")
            return

        selected_report_keys, selected_copy_keys = _normalize_selected_sections(
            selected_report_keys, selected_copy_keys
        )
        selected_sections = {
            "report": selected_report_keys,
            "copy": selected_copy_keys,
        }
        r_set = set(selected_report_keys)
        c_set = set(selected_copy_keys)

        pack_style_guide = (client_pack.get("style_guide") or "").strip()
        style_guide_ok = False
        if style_guide_file is not None:
            style_guide_content, style_guide_note, style_guide_ok = read_style_guide(style_guide_file)
            if style_guide_ok:
                st.caption(
                    f"Style guide override loaded: `{style_guide_note}` "
                    f"({len(style_guide_content):,} characters)."
                )
            else:
                st.warning(f"Uploaded style guide not applied: {style_guide_note}")
                if pack_style_guide:
                    style_guide_content = pack_style_guide
                    style_guide_note = f"clients/{client_id}/style-guide.md (upload failed)"
                    style_guide_ok = True
                else:
                    style_guide_content = (
                        f"No usable style guide. Default to {locale_tone}."
                    )
                    style_guide_note = "None"
        elif pack_style_guide:
            style_guide_content = pack_style_guide
            style_guide_note = f"clients/{client_id}/style-guide.md"
            style_guide_ok = True
            st.caption(
                f"Using client pack style guide `{style_guide_note}` "
                f"({len(style_guide_content):,} characters)."
            )
        else:
            style_guide_content = f"No custom style guide. Default to {locale_tone}."
            style_guide_note = "None"

        copy_targets = (
            "Final WYSIWYG PDP Copy and HTML PDP Copy"
            if "html" in r_set
            else "Final WYSIWYG PDP Copy"
        )
        style_guide_writing_rule = (
            f"Apply the Customer Style Guide / Brand Rules below as the authority for voice, tone, "
            f"terminology, structure, and presentation when writing {copy_targets}. "
            "If the guide conflicts with the default section list, follow the guide"
            + (" and note the deviation in the Research Summary." if "research_summary" in r_set else ".")
            if style_guide_ok
            else f"No usable style guide was provided; use {locale_tone}."
        )
        retention_mode = COPY_RETENTION_MODES[copy_retention]
        copy_retention_writing_rule = retention_mode["instruction"]

        deliverable_names = ", ".join(
            s["heading"] for s in REPORT_SECTIONS if s["key"] in r_set
        )
        work_steps = [
            "Use WebSearch to research and verify the subject product (manufacturer sources preferred; disclose limits).",
            "Use WebSearch to find and review exact-match competitor PDPs when available.",
        ]
        if "how_it_compares" in c_set:
            mirror_html = " and HTML" if "html" in r_set else ""
            summary_why = " and say why in the Research Summary" if "research_summary" in r_set else ""
            work_steps.append(
                f"Separately WebSearch alternative products for a possible **How it compares** table. "
                f"Include that table in the Final WYSIWYG PDP Copy{mirror_html} only if at least three "
                f"suitable alternatives have verified, comparable specs; otherwise omit it{summary_why}."
            )
        work_steps.append(
            f"Produce ONLY these requested deliverables in order: {deliverable_names}."
        )
        work_steps.append(
            f"During the PDP writing phase ({copy_targets}), actively apply the Customer Style Guide "
            f"rules above and the Copy retention mode selected for this run."
        )
        required_work_block = "\n".join(
            f"{i}. {step}" for i, step in enumerate(work_steps, start=1)
        )

        blacklist = client_cfg.get("blacklist") or []
        blacklist_note = (
            f"Local site blacklist for this client: {', '.join(blacklist)}."
            if blacklist
            else "No local site blacklist entries for this client."
        )
        user_prompt = f"""
Please optimize the following Subject PDP URL using the Ecommerce PDP Optimizer skill rules
and the active client brand pack.

Client: {client_cfg['display_name']} ({client_id})
Subject PDP URL: {subject_url}

Customer Style Guide / Brand Rules:
{style_guide_content}

Style guide writing instruction:
{style_guide_writing_rule}

Copy retention mode: {retention_mode["short"]}
Copy retention writing instruction:
{copy_retention_writing_rule}

Required work:
{required_work_block}

Buyer-focused, neutral, no unsupported marketing claims. {units_pref}.
{blacklist_note}
"""
        api_key = keys.get(PROVIDER_KEY_MAP[provider], "")
        model_label = selected["label"] if selected else model
        with st.spinner(f"Running {model_label}… analyzing page and generating assets…"):
            try:
                result = generate(
                    provider=provider,
                    model=model,
                    api_key=api_key,
                    system_prompt=load_system_prompt(
                        copy_retention=copy_retention,
                        report_keys=selected_report_keys,
                        copy_keys=selected_copy_keys,
                        brand_rules=client_pack.get("brand_rules") or "",
                        locale_tone=locale_tone,
                        blacklist=blacklist,
                    ),
                    user_prompt=user_prompt,
                )
                result_text = result["content"]
                usage = {
                    "input_tokens": result["input_tokens"],
                    "output_tokens": result["output_tokens"],
                    "total_tokens": result["total_tokens"],
                    "cached_input_tokens": result.get("cached_input_tokens", 0),
                    "cost_usd": result.get("cost_usd"),
                    "pricing_note": result.get("pricing_note", ""),
                }
                report = save_report(
                    subject_url=subject_url,
                    provider=provider,
                    model=model,
                    result_text=result_text,
                    client_id=client_id,
                    style_guide_note=style_guide_note,
                    copy_retention=copy_retention,
                    selected_sections=selected_sections,
                    usage=usage,
                )
                st.session_state["active_report_id"] = report["id"]
                st.session_state["result_text"] = result_text
                st.session_state["result_meta"] = {
                    "subject_url": subject_url,
                    "provider": provider,
                    "model": model,
                    "model_label": model_label,
                    "client_id": client_id,
                    "client_name": client_cfg["display_name"],
                    "copy_retention": copy_retention,
                    "selected_sections": selected_sections,
                    "usage": usage,
                }
                st.success(
                    f"Optimization complete — saved as report `{report['id']}` · "
                    f"est. cost **{format_cost(usage.get('cost_usd'))}**"
                )
            except Exception as e:
                st.error(f"An error occurred during generation: {e}")
                return

    if "result_text" in st.session_state:
        st.divider()
        meta = st.session_state.get("result_meta", {})
        if meta:
            retention_key = meta.get("copy_retention") or "retain"
            retention_label = COPY_RETENTION_MODES.get(
                retention_key, COPY_RETENTION_MODES["retain"]
            )["short"]
            client_bit = meta.get("client_name") or meta.get("client_id") or ""
            st.caption(
                (f"{client_bit} · " if client_bit else "")
                + f"{meta.get('provider', '')} · {meta.get('model', '')} · "
                f"copy: {retention_label} · {meta.get('subject_url', '')}"
            )
        usage = meta.get("usage") or {}
        if usage:
            render_run_cost(usage)
        st.subheader("Optimization Report & Assets")
        render_report_tabs(
            st.session_state["result_text"],
            key_prefix="live",
            selected_sections=meta.get("selected_sections"),
        )
    else:
        st.info(
            "Choose a **Client**, enter a Subject PDP URL, pick a model, then click **Optimize PDP**."
        )


def page_pricing() -> None:
    st.header("Model Pricing")
    st.caption(
        "USD per 1M tokens for models available in this app. "
        "OpenAI figures use Standard short-context rates; Google figures use paid-tier rates."
    )
    st.dataframe(pricing_rows(), use_container_width=True, hide_index=True)

    st.subheader("FAQ: which model tier should I use?")
    st.caption(
        "This app needs long instruction-following, web research, strict sourcing, and a full "
        "multi-section report. Pick a tier for that workload—not just the cheapest sticker price."
    )

    with st.expander("Best everyday default", expanded=True):
        st.markdown(
            f"""
- **{DEFAULT_PROVIDER} · Gemini 4 Hydrogen** (app default) — good everyday Gemini option
  with Google Search grounding and thinking tokens included.
- **Anthropic · Claude Sonnet 5.5** — strong everyday balance of quality and
  instruction-following.
- **OpenAI · GPT-6.1 Sol** — solid alternative with Responses + web search.
- **OpenAI · GPT-6.1 Terra** — similar OpenAI path at a lower rate when Sol is more than you need.
            """.strip()
        )

    with st.expander("Best quality / hard PDPs"):
        st.markdown(
            """
Use these when the product page is messy, competitors are ambiguous, or gap validation must be
especially careful:

- **Anthropic · Claude Opus 5.5** — top pick for careful agentic research on this skill.
- **OpenAI · GPT-6 Astra** — highest OpenAI ceiling; expensive; use for the hardest runs.
- **Google · Gemini 4 Carbon** — strongest Gemini reasoning / long synthesis.
- **Google · Gemini 4 Argon** — same Gemini 4 class as Carbon with usually fewer tokens
  per turn (often better cost/latency at the same list rate).
            """.strip()
        )

    with st.expander("Fast / cheap (drafts & smoke tests)"):
        st.markdown(
            """
Fine for quick drafts or checking the pipeline. Weaker for strict source-authority work:

- **OpenAI · GPT-6 Luna** or **GPT-5.6 Luna**
- **Google · Gemini 3.8 Flash** or **Gemini 3.5 Flash-Lite**
- **Anthropic · Claude Haiku 5.5** — only when speed/cost matter more than depth
            """.strip()
        )

    with st.expander("Practical setup"):
        st.markdown(
            f"""
1. Leave **{DEFAULT_PROVIDER} · Gemini 4 Hydrogen** as the default for normal runs.
2. Step up to **Opus 5.5**, **GPT-6 Astra**, or **Gemini 4 Carbon/Argon** for hard PDPs.
3. Use Luna / Flash / Haiku only for drafts or smoke tests.

Estimated cost on each completed run still depends on tokens used (research/tool context can
dominate). Compare the pricing table above, then check the run cost metrics after Optimize.
            """.strip()
        )

    st.subheader("Official sources")
    for provider, url in PRICING_SOURCES.items():
        st.markdown(f"- [{provider} pricing]({url})")

    st.info(
        "Batch, Flex, Fast, Ultrafast, long-context, and cache rates may differ. "
        "Check the linked docs before estimating production spend."
    )


def page_saved_reports() -> None:
    st.header("Saved Reports")
    reports = list_reports()
    if not reports:
        st.info("No saved reports yet. Run an optimization to create one.")
        return

    labels = {
        r["id"]: (
            f"{format_created_at(r['created_at'])} · {r['model']} · "
            f"{format_cost(r.get('cost_usd'))} · {r['subject_url']}"
        )
        for r in reports
    }
    selected_id = st.selectbox(
        "Select a report",
        options=[r["id"] for r in reports],
        format_func=lambda rid: labels.get(rid, rid),
        index=0,
    )

    if st.button("Delete selected report"):
        delete_report(selected_id)
        if st.session_state.get("active_report_id") == selected_id:
            st.session_state.pop("result_text", None)
            st.session_state.pop("result_meta", None)
            st.session_state.pop("active_report_id", None)
        st.success("Report deleted.")
        st.rerun()

    report = load_report(selected_id)
    if not report:
        st.error("Could not load that report.")
        return

    st.divider()
    st.markdown(f"**URL:** {report.get('subject_url', '')}")
    retention_key = report.get("copy_retention") or "retain"
    retention_label = COPY_RETENTION_MODES.get(
        retention_key, COPY_RETENTION_MODES["retain"]
    )["short"]
    client_bit = report.get("client_id") or ""
    st.caption(
        (f"client: {client_bit} · " if client_bit else "")
        + f"{report.get('provider', '')} · {report.get('model', '')} · "
        f"created {format_created_at(report.get('created_at', ''))} · "
        f"copy: {retention_label} · "
        f"style guide: {report.get('style_guide_note') or 'None'}"
    )
    render_run_cost(report.get("usage") or {})
    render_report_tabs(
        report.get("result_text", ""),
        key_prefix=f"saved_{selected_id}",
        selected_sections=report.get("selected_sections"),
    )


# --- App shell ---
st.set_page_config(
    page_title="Ecommerce PDP Optimizer",
    page_icon="🛒",
    layout="wide",
)

st.title("🛒 Ecommerce Product Detail Page (PDP) Optimizer")
st.markdown(
    "Research, validate, and optimize ecommerce PDP copy, HTML, and structured JSON-LD schema "
    "based on strict source authority rules and customer style guides."
)

with st.sidebar:
    st.header("Navigation")
    nav = st.radio(
        "Go to",
        options=["New Optimization", "Saved Reports", "Brand Pack", "Model Pricing"],
        label_visibility="collapsed",
    )
    st.divider()
    keys = load_api_keys()
    configured = sum(1 for v in keys.values() if v)
    st.caption(f"API keys configured: {configured}/3")
    st.caption(f"Saved reports: {len(list_reports())}")
    st.caption(f"Models available: {sum(len(v) for v in MODELS.values())}")

if nav == "Saved Reports":
    page_saved_reports()
elif nav == "Brand Pack":
    page_brand_pack()
elif nav == "Model Pricing":
    page_pricing()
else:
    page_new_run()
