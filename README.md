# Ecommerce PDP Optimizer

Streamlit app that researches, validates, and rewrites ecommerce product detail pages (PDPs). It produces audit notes, WYSIWYG copy, HTML, and Product JSON-LD using client brand packs and the rules in [`SKILL.md`](SKILL.md).

## Features

- **New Optimization** — pick a client, provider/model, subject PDP URL, and copy-retention mode; optional style-guide override upload
- **Saved Reports** — browse, reopen, and delete past runs (local JSON or Neon Postgres)
- **Brand Pack** — browse seed/user packs; **Add brand** from a site URL (fetch + LLM draft); edit/activate/delete user packs
- **Model Pricing** — compare OpenAI, Anthropic, and Google token rates used by the app

Providers: **Google** (default), **Anthropic**, **OpenAI**. Default model when Google is configured: Gemini 4 Hydrogen.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

App opens at [http://localhost:8501](http://localhost:8501).

A Dev Container / Codespaces config is in [`.devcontainer/`](.devcontainer/) and starts Streamlit on port `8501`.

## API keys

Configure at least one provider key via environment variables or Streamlit secrets (no in-app key form):

| Provider   | Env vars                                      |
|------------|-----------------------------------------------|
| OpenAI     | `OPENAI_API_KEY`                              |
| Anthropic  | `ANTHROPIC_API_KEY`                           |
| Google     | `GOOGLE_API_KEY`, `GOOGLE_AI_API_KEY`, or `GEMINI_API_KEY` |

Precedence: environment variables → Streamlit secrets. On Streamlit Community Cloud, set secrets in the app settings.

## Client brand packs

Each client lives under `clients/<id>/` and must include:

| File              | Purpose                                      |
|-------------------|----------------------------------------------|
| `config.yaml`     | `id`, `display_name`, `locale`, `units`, `site_domain`, optional `blacklist`, `example_pdp` |
| `brand-rules.md`  | Standing policy overrides of `SKILL.md`: locale/units, title formula, section shape, comparison policy, authority, hard claim bans. Injected into the **system** prompt. |
| `style-guide.md`  | Writing craft: brand one-liner, voice/tone, copy preferences (lengths, bullets vs prose, FAQ count), terminology. Injected into the **user** message; can be replaced per run via upload. |

Keep content non-overlapping: put each rule in exactly one file. If it must override the skill, use `brand-rules.md`. If it is how the prose should feel or be shaped, use `style-guide.md`.

Bundled packs: `sgs` (SGS Engineering, en-GB / metric), `designpublic` (Design Public, en-US / imperial mixed), `tagstand` (Tagstand, en-US / metric).

### Adding a client

1. **In the app (recommended):** Brand Pack → **Add brand** → paste a TLD/homepage URL (optional sample PDP) → review the draft → save as `draft` or `active`.
2. **Git seed:** copy an existing `clients/<id>/` folder, set `config.yaml`, and fill the markdown files. Redeploy to ship seeds.

The client selectbox lists git seeds plus **active** user packs for the current environment. Drafts stay on Brand Pack until activated.

User packs never overwrite shipped seed ids (v1 blocks id clashes). Local and Streamlit stores stay separate: use local JSON when no DB URL is set, or a different Neon database than production.

## Report & brand pack storage

- **Reports — default:** JSON under `data/reports/` (gitignored)
- **User brand packs — default:** JSON under `data/brand_packs/` (gitignored)
- **Optional (both):** Neon / Postgres when `DATABASE_URL` or `NEON_DATABASE_URL` is set (env or Streamlit secrets / `connections.neon`)

Git packs under `clients/` are read-only seeds in every environment; they are not synced from local user packs into Streamlit.

## Project layout

```
app.py           # Streamlit UI
llm.py           # Multi-provider generation + pricing
brand_kit.py     # Site fetch + brand-kit synthesis
clients.py       # Brand pack loader (disk seeds ∪ env user store)
storage.py       # API keys (env/secrets) + report / brand-pack persistence
SKILL.md         # Optimization skill / research rules
clients/         # Git-seeded per-client brand packs
data/            # Local reports + brand packs (mostly gitignored)
requirements.txt
```

## How a run works

1. Load the selected client pack (locale, units, blacklist, brand rules, style guide).
2. Build the **system** prompt from `SKILL.md` + brand rules (+ blacklist, delivery/retention options).
3. Build the **user** message with the subject PDP URL and style guide (or an uploaded override).
4. Call the chosen LLM; render deliverables (Issues, Research Summary, Gap Validation, WYSIWYG / HTML copy, JSON-LD, Sources) and save the report.

Claim authority follows `SKILL.md`: manufacturer docs for specs; competitor PDPs for discovery only; no fabricated or unverified claims.

## Dependencies

See [`requirements.txt`](requirements.txt): Streamlit, OpenAI / Anthropic / Google SDKs, python-docx, PyYAML, psycopg2-binary.
