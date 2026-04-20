# PricingIQ — Design Document

**A structured-workflow SaaS for small-business pricing recommendations, reviewed by a CPA firm and used by SMB clients.**

---

## 1. Product Summary

PricingIQ turns messy business data (PDFs, Word docs, spreadsheets, pasted notes) into a standardized, defensible pricing recommendation package. Every project produces the same Excel workbook with the same five tabs, regardless of input quality.

It is **not** a chatbot. The user's primary surface is a guided workflow:

1. Create a **workspace** (one per business).
2. Start a **project** inside the workspace.
3. Upload files and/or paste text.
4. Pick a **pricing objective** from a curated list.
5. Click **Generate Recommendation**.
6. Review the on-screen summary, download the **Excel workbook**, and see the run saved in **version history**.

The AI's job is ingestion, extraction, classification, explanation, and research — *not* arithmetic. Prices themselves are calculated by a deterministic **pricing rules engine** so that two runs with identical inputs produce identical numbers, which matters for CPA review and client trust.

---

## 2. Target Users and Roles

| Role | Who | Capabilities |
|---|---|---|
| **Client Owner** | Small-business owner | Create workspace, upload data, generate runs, download Excel, view history |
| **Client Member** | Employee at client | Contribute data and view outputs in their workspace only |
| **CPA Reviewer** | Our firm's staff | Read all client workspaces, leave notes, re-run a recommendation, override classifications |
| **CPA Admin** | Our firm's partner/admin | Manage users, manage workspaces, manage global pricing-objective library and prompt templates |

One business = one workspace. A single user can be invited into multiple workspaces (e.g., a bookkeeper working across several clients).

---

## 3. Architecture

### 3.1 High-level diagram

```
┌──────────────────────────────────────────────────────────────┐
│                         Browser (SPA)                        │
│   React + Vite + Tailwind  |  file upload, auth, dashboards  │
└───────────────────────────┬──────────────────────────────────┘
                            │ HTTPS / JWT
┌───────────────────────────▼──────────────────────────────────┐
│                    FastAPI Application                       │
│  ┌────────────┬──────────────┬──────────────┬─────────────┐  │
│  │ Auth /     │ Workspace /  │ Ingestion /  │ Pricing     │  │
│  │ RBAC       │ Project API  │ RAG service  │ Engine      │  │
│  └────────────┴──────────────┴──────────────┴─────────────┘  │
│  ┌────────────┬──────────────┬──────────────┬─────────────┐  │
│  │ LLM Client │ Excel        │ File Storage │ Background  │  │
│  │ (Claude)   │ Generator    │ Adapter      │ Jobs        │  │
│  └────────────┴──────────────┴──────────────┴─────────────┘  │
└──────┬──────────────┬──────────────┬───────────────┬─────────┘
       │              │              │               │
       ▼              ▼              ▼               ▼
  ┌─────────┐   ┌──────────┐   ┌──────────┐   ┌────────────┐
  │Postgres │   │ Vector   │   │ Object   │   │ Claude API │
  │(app DB) │   │ Store    │   │ Storage  │   │            │
  │         │   │(pgvector │   │ (S3 /    │   │            │
  │         │   │ or Chroma│   │  local)  │   │            │
  └─────────┘   └──────────┘   └──────────┘   └────────────┘
```

### 3.2 Component responsibilities

- **Auth / RBAC** — JWT sessions, password hashing, workspace membership, role checks.
- **Workspace / Project API** — CRUD for workspaces, projects, documents, text notes, runs.
- **Ingestion / RAG** — Parses uploaded files, chunks content, embeds chunks, stores them in the vector store keyed by `project_id`.
- **LLM Client** — Thin wrapper around Claude with strict JSON schemas, retries, and prompt templates.
- **Pricing Engine** — Deterministic Python module. Takes a structured `PricingInputs` object + objective and produces `PricingOutput`.
- **Excel Generator** — Uses `openpyxl` to render the five standardized tabs from `PricingOutput`.
- **Background Jobs** — A small job runner (FastAPI `BackgroundTasks` in the prototype, Celery/RQ in production) for long-running generation so the UI stays responsive.

---

## 4. Recommended Tech Stack

### Prototype (this repo)

| Layer | Choice | Reason |
|---|---|---|
| Backend | **FastAPI (Python 3.11)** | Async, fast, plays well with AI/ML libs |
| ORM | **SQLAlchemy 2.x** | Mature, explicit |
| DB | **SQLite** (dev) → **Postgres** (prod) | Zero-config prototype; clean migration path |
| Auth | **PassLib (bcrypt) + PyJWT** | Simple, stateless |
| Vector store | **Chroma** (local, file-backed) | Zero-config for prototype |
| Embeddings | **Voyage AI** (`voyage-3`) or **OpenAI `text-embedding-3-small`** | Swappable via adapter |
| LLM | **Claude `claude-sonnet-4-6`** (default) with `claude-opus-4-7` for hard extractions | Latest Claude; prompt caching for repeated templates |
| File parsing | `pypdf`, `python-docx`, `openpyxl`, `pandas` | Cover PDF / Word / Excel / CSV |
| Excel output | `openpyxl` | Rich formatting, formulas, tabs |
| Frontend | **React + Vite + TypeScript + Tailwind** (served as static build from FastAPI in prototype) | Fast dev loop, modern DX |
| Deployment | Docker + Render/Railway/Fly.io; Postgres managed; S3 for files | CPA-friendly hosting |

### Production upgrades

- Replace Chroma with **pgvector** on the same Postgres instance (one less moving part for CPA IT review).
- Move files to **S3** with server-side encryption and per-workspace prefixes.
- Add **Celery + Redis** for queued ingestion and generation.
- Add **SSO (Google / Microsoft)** for CPA staff.
- Add **audit log** table for every view/edit/export by CPA staff (required in any CPA hosting context).

---

## 5. User Flow

```
Sign up / log in
     │
     ▼
Workspaces list ─── create workspace (= one business)
     │
     ▼
Workspace dashboard
  ├─ Members (invite, role)
  ├─ Projects list
  └─ Create Project
         │
         ▼
Project workspace (single-page, tabbed)
  ├─ [1] Inputs
  │     ├─ Drag-and-drop upload (PDF, DOCX, XLSX, CSV, TXT)
  │     ├─ Paste-text box ("paste anything — notes, emails, prices")
  │     └─ Structured form (optional quick answers)
  ├─ [2] Objective
  │     └─ Dropdown with description, hints, and a "why choose this?" tooltip
  ├─ [3] Extracted Data (auto-populated after ingest)
  │     ├─ Categorized rows: costs, margins, competitors, segments, recurring revenue, constraints
  │     ├─ Confidence badge per row (High / Medium / Low)
  │     └─ Low-confidence rows surfaced for edit / reclassify (CPA reviewer or client)
  ├─ [4] Generate
  │     └─ Button → spinner → run appears in history
  └─ [5] Runs / Version History
        ├─ Each run: summary card, pricing table, assumptions, warnings
        ├─ Download Excel
        └─ "Re-run with tweaks" (clone inputs, edit, regenerate → new version)
```

CPA Reviewer sees the same UI for any workspace they belong to, plus a global **"Client workspaces"** index.

---

## 6. MVP / Prototype Feature Scope

**In scope for this prototype repo:**

- User signup/login (email + password), JWT auth.
- Workspaces with membership + roles (owner, member, cpa_reviewer).
- Projects scoped to a workspace.
- File upload (PDF, DOCX, XLSX, CSV, TXT) + pasted text.
- Parsing, chunking, embedding into a per-project Chroma collection.
- Claude-powered extraction into the standardized input schema.
- Objective dropdown with descriptions.
- Deterministic pricing engine with five objective strategies implemented.
- Five-tab Excel workbook export.
- Saved projects and pricing run **version history**.
- Cross-workspace visibility for `cpa_reviewer` role.

**Deferred (documented, not built):**

- Web research / competitor lookup tool use.
- Rich CPA review workflow (comments, approvals, lock-a-version).
- SSO, audit log, billing, email notifications.
- Competitive Positioning / Revenue-Impact / Calc-Logic / Data-Quality Excel tabs.
- Managed file storage (S3) — prototype stores on local disk.

---

## 7. Database Schema

Simplified (see `backend/app/models.py` for the code):

```
users(
  id, email UNIQUE, password_hash, full_name, system_role [client|cpa_reviewer|cpa_admin],
  created_at)

workspaces(
  id, name, business_name, industry, created_by_user_id, created_at)

workspace_members(
  id, workspace_id, user_id, role [owner|member|cpa_reviewer],
  UNIQUE(workspace_id, user_id))

projects(
  id, workspace_id, name, status, pricing_objective, created_by_user_id, created_at)

documents(
  id, project_id, filename, mime_type, size_bytes, storage_path,
  parse_status, parsed_at, uploaded_by_user_id, uploaded_at)

document_chunks(
  id, document_id, chunk_index, text, token_count,
  -- embedding stored in vector store; chunk row holds the metadata
  vector_id)

text_notes(
  id, project_id, content, created_by_user_id, created_at)

extracted_data_points(
  id, project_id, category [cost|margin|competitor|segment|recurring|constraint|product|service|market|other],
  key, value_text, value_number, unit, confidence FLOAT,
  source_type [document|note|form|assumption], source_ref, needs_review BOOL,
  created_at)

pricing_runs(
  id, project_id, version_number, pricing_objective,
  inputs_snapshot_json, -- frozen copy of all inputs at run time
  output_json,          -- full structured output
  excel_path,
  summary_markdown,
  status [pending|running|succeeded|failed],
  error_text,
  created_by_user_id, created_at)

pricing_recommendations(
  id, pricing_run_id, item_name, item_type [product|service|package|segment],
  unit, conservative_price, target_price, premium_price,
  expected_margin_pct, notes)

assumptions(
  id, pricing_run_id, category, text, confidence)

warnings(
  id, pricing_run_id, severity [info|warn|gap|critical], text, related_data_point_id NULL)
```

**Why immutable `inputs_snapshot_json` + `output_json` on `pricing_runs`:** lets version history stay reproducible and auditable even if the underlying `extracted_data_points` are edited later. Critical for CPA defensibility.

---

## 8. AI Workflow (Vectorization + RAG)

### 8.1 Ingestion pipeline

```
upload / paste
     │
     ▼
parse → normalized text + metadata (filename, section, page)
     │
     ▼
chunk (target 800 tokens, 120-token overlap, semantic-break aware for headings/tables)
     │
     ├─► embed (batch) ─► Chroma collection "project_{id}"
     │                      metadata: {project_id, document_id, chunk_index, page, section}
     │
     └─► enqueue extraction job for the project
```

### 8.2 Extraction (RAG + structured output)

For each of the seven categories (costs, margins, competitors, segments, recurring revenue, pricing constraints, service/product details), we:

1. Run a **category-specific retrieval** against the project's vector collection using curated seed queries (e.g., for "costs": *"COGS, cost of goods, unit cost, hourly cost, overhead, materials cost"*).
2. Feed the top chunks (with page / filename citations) plus any structured form inputs into Claude with a **strict JSON-schema** system prompt. Claude returns `DataPoint[]` with `{category, key, value, unit, confidence, source_ref, rationale}`.
3. Each `DataPoint` is persisted; `confidence < 0.6` sets `needs_review=True` and the row surfaces in the UI for the client or CPA reviewer.

### 8.3 Assumption and gap generation

A second pass asks Claude: *"Given these extracted data points and the user's pricing objective, what critical inputs are missing for a defensible recommendation? For each, propose a reasonable default assumption and flag it."* The returned assumptions feed both the pricing engine and the `assumptions` table.

### 8.4 Research (optional, future)

When enabled, a `research` tool is exposed to Claude that can call a web-search + fetch backend. Results are cited and stored as `text_notes` of type `research` so CPA reviewers can audit the source. Gated behind a CPA-admin feature flag for the prototype.

### 8.5 Summary generation

After the pricing engine runs, Claude writes the executive summary from the deterministic output — never invents numbers. Prompted with: *"You may not change any numbers. Explain the recommendation in plain English for a small-business owner, reference the pricing objective, and call out the top three assumptions and the top three data gaps."*

### 8.6 Prompt-caching + model routing

- Use `claude-sonnet-4-6` for extraction and summary.
- Escalate to `claude-opus-4-7` on low-confidence passes or when a document >40 pages.
- Use **prompt caching** on system prompts, the JSON schema, and the pricing-objective library — these are identical across runs.

---

## 9. Pricing Engine Design

The pricing engine is **pure Python, deterministic, and unit-tested**. It never calls an LLM.

### 9.1 Canonical input

```python
class PricingInputs:
    objective: Objective          # one of the 7 enum values
    items: list[Item]             # products / services / packages
    costs: Costs                  # fixed, variable, per-unit
    market: MarketContext         # competitor prices, positioning
    segments: list[Segment]       # customer types with willingness-to-pay hints
    recurring: RecurringContext   # ARR, churn, expansion
    constraints: Constraints      # floors/ceilings, regulatory, contractual
    assumptions: list[Assumption] # labeled, so output can echo them
```

### 9.2 Strategy per objective

| Objective | Core formula (sketch) |
|---|---|
| **Profit margin optimization** | `price = unit_cost / (1 - target_margin)`; pick `target_margin` from objective hint or default 40%. Scenario band = ±15%. |
| **Competitive pricing** | Anchor on median competitor price; place target at percentile driven by positioning (budget=30th, parity=50th, premium=75th). |
| **Market share growth** | Undercut median competitor by 10–20% while enforcing `price >= unit_cost * (1 + min_margin)`. |
| **Recurring revenue optimization** | Optimize for `LTV = ARPU / churn`; run a small grid over ARPU tiers to maximize LTV given elasticity assumption. |
| **Break-even plus target margin** | `price = (fixed_cost / expected_volume + variable_cost) * (1 + target_margin)`. |
| **Value-based** | Start from segment-reported willingness-to-pay; clamp to `[cost*(1+floor_margin), WTP_p90]`. |
| **Other / custom** | Hybrid: weighted blend of margin and competitive with weights from user input. |

Every strategy returns, **per item**, a `(conservative, target, premium)` triple plus expected margin and a strategy-alignment note.

### 9.3 Why deterministic?

- CPA reviewers can trace every number.
- Unit-testable — regressions can't sneak in via prompt drift.
- Two runs with identical inputs always return identical Excel, which makes version-to-version diffs meaningful.

---

## 10. Excel Workbook Design

Filename pattern: `PricingIQ_{business}_{project}_v{n}_{YYYYMMDD}.xlsx`

Every workbook has the **same five tabs in the same order** so a CPA reviewing 50 clients sees the same layout every time.

### Tab 1 — Executive Summary
- Business name, project, pricing objective, run date, run version.
- Key findings (3–5 bullets).
- Recommended pricing ranges table (item → conservative / target / premium).
- Top assumptions (3).
- Top warnings / data gaps (3).
- Footer: "Generated by PricingIQ • Reviewed by {CPA firm}".

### Tab 2 — Business Inputs
- Structured view of extracted + user-provided inputs, grouped by category.
- Columns: Category, Key, Value, Unit, Source (document or note), Confidence.
- Conditional formatting: Low confidence → amber.

### Tab 3 — Assumptions
- Inferred assumptions (with rationale), pricing-logic assumptions, market/business assumptions.
- Columns: Category, Assumption, Rationale, Confidence, Impact-if-wrong (Low/Med/High).

### Tab 4 — Pricing Recommendations
- One row per item (product / service / package / segment).
- Columns: Item, Type, Unit, Conservative, Target, Premium, Expected Margin, Strategy Notes.
- Formulas where useful (e.g., margin = (price - cost) / price) so reviewers can tweak cost in-cell and see downstream impact.

### Tab 5 — Scenario Analysis
- Three rows (Conservative / Target / Premium) × columns for blended revenue, blended margin %, est. volume assumption, revenue delta vs. current.
- Small bar chart comparing revenue across scenarios.

### Future tabs (designed, not in prototype)
- **Competitive Positioning** — competitor name, price, positioning, source.
- **Revenue & Margin Impact** — month-by-month projected impact vs. current pricing.
- **Calculation Logic** — full formulas used per item (audit trail).
- **Data Quality Flags** — every `needs_review` data point with source and suggested action.

---

## 11. Security, Privacy, Compliance

- **Tenant isolation** — every query is scoped by `workspace_id`; vector collections are per-project.
- **At-rest encryption** — Postgres + S3 SSE in production.
- **PII minimization** — LLM prompts include a redaction pass for SSNs, EINs, and account numbers.
- **BAA / DPA posture** — Anthropic API usage documented; no training on customer data (via `anthropic-beta` flags already the default).
- **Audit log (production)** — every view/edit/export by CPA staff is logged with actor, workspace, resource, and timestamp.
- **Data retention** — per-workspace retention policy (default: keep all runs; raw files deletable on client request).

---

## 12. How This Becomes Commercially Viable for the CPA Firm

### 12.1 Positioning
- Pitch as **"CPA-reviewed pricing analysis"** — the AI does the work, the firm puts its name on the output. The Excel has the firm's logo in the footer.
- Sell on **defensibility**: every recommendation has a traceable source, an assumption list, and a version history.

### 12.2 Packaging
- **Done-With-You (entry tier)** — client uploads data, firm reviews the run before it's "released" to client.
- **Self-Serve (growth tier)** — client operates solo; firm gets a quarterly summary across the book of business.
- **Annual repricing retainer** — quarterly re-runs as part of an advisory package.

### 12.3 Revenue ideas
- Per-workspace monthly SaaS fee ($49–$199/mo tier by business size).
- Per-project "pricing package" fee ($500–$2,500) with CPA signoff.
- Upsell: custom Excel branding, white-label portal for other CPA firms.

### 12.4 Firm-side leverage
- **Portfolio dashboard** for the firm: across all client workspaces, show avg. recommended margin, # of runs/month, clients with declining margins, clients flagged by data-gap count. This turns the tool into a lead-gen engine for advisory services.
- **Prompt / pricing-library editing** is admin-only, so the firm's point of view shows up in every client's output — that's the moat versus a generic chatbot.

### 12.5 Why this beats a chatbot
- Repeatable artifact (Excel) that clients can share with lenders, investors, boards.
- Version history = "we re-priced in Q2 and here is the delta."
- Deterministic numbers = reviewable by a CPA without replaying a conversation.
- Role-based access = a firm can actually put this in front of regulated clients.

---

## 13. Open Questions / Next Iteration

1. Do we want a CPA **approval gate** before a run is visible to the client? (Trivial to add — `status=draft|approved` on `pricing_runs`.)
2. Industry packs — service vs. product vs. SaaS have meaningfully different objective weightings. Worth a per-industry objective library.
3. Elasticity estimation — prototype uses static defaults; a future version could estimate from historical pricing-change data.
4. Integrations — QuickBooks / Xero import would remove 80% of the manual upload friction.
