# Ecommerce PDP Optimizer

Streamlit app that researches, validates, and rewrites ecommerce product detail pages (PDPs). It produces audit notes, WYSIWYG copy, HTML, and Product JSON-LD using client brand packs and the rules in [`SKILL.md`](SKILL.md).

## Features

- **New Optimization** — pick a client, provider/model, subject PDP URL, and copy-retention mode; optional style-guide override upload
- **Saved Reports** — browse, reopen, and delete past runs (local JSON or Neon Postgres)
- **Brand Pack** — inspect the active client’s config, brand rules, and style guide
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

To add a client, copy an existing folder, set `config.yaml`, and fill in the markdown files. The app discovers packs that have a `config.yaml`.

## Report storage

- **Default:** JSON files under `data/reports/` (gitignored)
- **Optional:** Neon / Postgres when `DATABASE_URL` or `NEON_DATABASE_URL` is set (env or Streamlit secrets / `connections.neon`)

## Project layout

```
app.py           # Streamlit UI
llm.py           # Multi-provider generation + pricing
clients.py       # Brand pack loader
storage.py       # API keys (env/secrets) + report persistence
SKILL.md         # Optimization skill / research rules
clients/         # Per-client brand packs
data/            # Local reports (mostly gitignored)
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
