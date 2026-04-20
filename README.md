# PricingIQ — SMB Pricing Recommendations (prototype)

A CPA-firm-hosted, AI-assisted web app that turns messy small-business data into
standardized pricing recommendation packages (on-screen + downloadable Excel).

> Full product architecture, database schema, AI/RAG design, pricing-engine
> strategies, Excel workbook design, and commercial-viability suggestions are in
> [`DESIGN.md`](./DESIGN.md). This README is just how to run the prototype.

## What this prototype includes

- FastAPI backend (Python 3.11) with SQLite, JWT auth, workspaces, projects, documents, notes, extracted data, pricing runs, version history.
- End-to-end RAG pipeline: parse (PDF/DOCX/XLSX/CSV/TXT) → chunk → embed → store in Chroma (or JSON fallback).
- Claude-powered extraction with strict JSON and a category-specific retrieval pass.
- Deterministic **pricing rules engine** with seven objective strategies.
- Five-tab **Excel workbook** generator (`openpyxl`).
- A single-file vanilla JS frontend served by FastAPI (no build step required).
- CPA-reviewer role with visibility into every workspace.

Designed to be reviewed by a CPA firm and used by SMB clients.

## Quick start

```bash
# 1. Python deps
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Config
cp .env.example .env
# edit .env: set ANTHROPIC_API_KEY=sk-ant-... if you have one
# (the app runs WITHOUT a key via offline stubs, so you can demo the flow)

# 3. Run
uvicorn backend.app.main:app --reload --port 8000
```

Open <http://localhost:8000/> and:

1. **Sign up** — pick `client` to act as a business owner, or `cpa_reviewer` / `cpa_admin` to act as firm staff (firm staff can see every workspace).
2. **Create a workspace** — one per business.
3. **Create a project** inside the workspace.
4. **Upload files or paste notes** (costs sheets, price lists, competitor notes, emails — mix of formats is fine).
5. **Pick a pricing objective** from the curated list.
6. **Generate recommendation** — the app runs extraction → pricing engine → summary → Excel.
7. **Download the Excel** or review the on-screen tables.
8. **Generate again** — each run becomes a new version in history.

## Project layout

```
backend/app/
  main.py                   # FastAPI entry, static hosting
  config.py                 # env + paths
  db.py  models.py schemas.py  auth.py
  routes/
    auth_routes.py workspace_routes.py project_routes.py
  services/
    parsers.py              # pdf / docx / xlsx / csv
    chunker.py              # char-based with overlap
    embeddings.py           # mock | voyage | openai
    vectorstore.py          # Chroma + JSON fallback
    llm.py                  # Claude wrapper (offline stub if no key)
    objectives.py           # objective library
    extraction.py           # category-specific RAG extraction
    pricing_engine.py       # deterministic strategies
    excel_generator.py      # 5-tab workbook
    ingestion.py            # parse+chunk+embed orchestrator
    orchestrator.py         # end-to-end run orchestrator

frontend/
  index.html app.css app.js  # vanilla JS SPA, no build step

DESIGN.md                    # full design doc (read this first)
```

## Notes on the prototype defaults

- **No API key?** `EMBEDDING_PROVIDER=mock` produces deterministic hash-based embeddings and `llm.py` falls back to a small offline stub so the full flow works without external services. Add `ANTHROPIC_API_KEY` to enable real extraction and summaries.
- **SQLite** is used for dev. Switch `DATABASE_URL` to Postgres for production; schema translates cleanly.
- **Local file storage** — uploads go under `./storage/uploads`. Swap for S3 behind the `storage_path` field in production.
- **Chroma** persists to `./storage/chroma`. If Chroma isn't installable in your environment, the vector store transparently falls back to per-project JSON files.

## Testing the Excel output quickly

A minimal smoke test lives in `scripts/smoke.py`:

```bash
python scripts/smoke.py
```

It builds a PricingInputs from a hand-made set of data points and writes a
workbook to `./storage/exports/` so you can open it and inspect the 5 tabs
without touching the UI.
