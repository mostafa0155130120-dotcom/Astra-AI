# Astra AI ✦

A multi-agent AI assistant for students and knowledge workers. Astra combines a Next.js web client, FastAPI API, PostgreSQL persistence, and a LangGraph supervisor.

## Eight specialist agents

- **Research:** live web discovery with source URLs and transparent search limitations.
- **Coding:** programming help, debugging, and safe static Python snippet inspection (no arbitrary code execution).
- **RAG / Knowledge:** user-uploaded PDF, DOCX, TXT, CSV, and XLSX retrieval with filename/page citations. XLSX ingestion and profiling cover every non-empty worksheet.
- **Task:** create, list, filter, complete, and delete workspace tasks; set priority when creating.
- **Memory:** save, list, search, and delete user-scoped workspace memories.
- **Email:** produce ready-to-send drafts; optionally connect a user's Gmail account and send only after explicit confirmation when OAuth is configured.
- **Data Analyst:** deterministic CSV and XLSX profiling (active worksheet for XLSX), missing/duplicate checks, numeric and categorical summaries, and descriptive correlations.
- **Browser:** safe read-only fetching and analysis of one public static webpage.

The agents have distinct instructions and tool paths, but share a LangGraph supervisor and Gemini model adapter. They are not eight independent model deployments.

## Application features

- Responsive Next.js chat interface, account registration/sign-in, guest workspaces, and same-origin API proxy.
- FastAPI bearer-token authentication and user-scoped conversations.
- SQLAlchemy async models backed by PostgreSQL.
- Document upload with optional Gemini dense embeddings, hybrid BM25/TF-IDF/dense reciprocal-rank fusion, explainable reranking, and MMR. If embeddings are unavailable, retrieval falls back to the lexical hybrid path.
- Per-user Gmail OAuth connection, encrypted refresh-token storage, status/disconnect, and explicit user-confirmed sending. Gmail requires owner-configured Google OAuth credentials.
- GitHub Actions CI, Docker Compose, and a Render Blueprint starter.

## Quick start

1. Copy .env.example to .env and set a long random SECRET_KEY.
2. Set GOOGLE_API_KEY to enable Gemini responses and optional dense document embeddings. Embeddings use EMBEDDING_MODEL (default gemini-embedding-001) and EMBEDDING_DIMENSIONS (default 768).
3. Start services: docker compose up --build.
4. Open the web app at http://localhost:3000 and API docs at http://localhost:8000/docs.

For local development without Docker, install backend/requirements.txt, run the API from backend with uvicorn app.main:app --reload, then install frontend packages and run npm run dev from frontend.

## Important limitations

Astra is an evolving MVP, not yet a production-ready general-purpose autonomous agent platform.

- Dense retrieval uses Gemini embeddings stored as JSON vectors in PostgreSQL and currently scans a bounded set of the authenticated user's chunks; it is suitable for the MVP, not a large-scale vector index. Existing documents can be embedded in batches through POST /documents/embeddings/backfill. If embedding configuration/provider calls fail, Astra falls back to lexical hybrid retrieval. Scanned PDFs need OCR.
- Data analysis is bounded deterministic profiling (up to 5,000 rows and 30 displayed columns), not arbitrary pandas/Python or SQL execution. XLSX ingestion and profiling cover every non-empty worksheet.
- Research snippets are unverified leads and search availability depends on external providers.
- Browser supports one static public page and does not automate a real browser.
- Gmail requests only the gmail.send and basic OpenID/email scopes; it does not read the mailbox. Sending requires a connected account and explicit user confirmation. Google OAuth test users/verification and production credentials must be configured by the owner.
- Coding performs static inspection only and does not run code in a sandbox.
- Agent execution is synchronous; durable jobs, retries, cancellation, and streaming are not implemented.
- Database schema changes are not yet managed by Alembic migrations; rate limiting, account recovery, monitoring, and backup/restore processes remain required.

Read docs/implementation-status.md, docs/architecture.md, and docs/production-readiness.md before using Astra with real users. Never commit credentials; configure secrets in the hosting environment.


### Structure-aware document intelligence

- Preserve source page numbers and the nearest detected section heading when chunking extracted PDF and TXT text; DOCX heading styles are retained as section context.
- Extract DOCX tables, CSV files, and each XLSX worksheet as labelled row-level chunks so column names remain attached to their values during retrieval.
- Store compact chunk provenance (`kind`, `section`, and table row/column metadata) in an additive JSON column. Existing databases receive an idempotent startup migration; legacy chunks default to empty structure metadata.
- Carry section/table provenance into document previews, search results, RAG context, and the per-run retrieval explanation without exposing embeddings.
- Keep current file-size limits, authenticated owner filters, lexical fallback, and explicit scanned-PDF/OCR limitation.
- Add focused tests for heading/page attribution, row-to-header preservation, and bounded paragraph splitting.


### Parent-child retrieval context expansion
- Retrieve precise child chunks with the existing dense/lexical hybrid ranker, then attach up to two nearby chunks on either side from the same document and structural section (or same page for unsectioned text).
- Keep matched evidence separate from neighbouring context in the prompt; enforce a per-hit context character budget and preserve child chunk IDs, related chunk IDs, and source pages for provenance.
- Never expand across document IDs, section boundaries, or paragraph/table-row types. Summary requests retain their existing whole-document path.
- Expose the number of additional context chunks and their pages in run-level source history and the frontend retrieval explanation.
- Add regression tests for same-section expansion, document/section/page boundaries, and context size limits.


### Structured table analysis
- Preserve table headers and original cell values as structured chunk metadata, alongside the human-readable labelled row text used by semantic and lexical retrieval.
- The data analyst reads structured CSV/XLSX rows directly, while retaining compatibility with legacy JSON-serialized row chunks.
- Add deterministic, question-aware calculations for explicit sum, average, minimum, maximum, and count requests. Numeric measures and categorical grouping columns must be named in the question; grouped aggregates are calculated from aligned rows, not inferred from retrieved snippets.
- Arabic and English aggregate/grouping cues are supported. Ambiguous or unnamed columns produce an explicit limitation rather than a guessed calculation.
- All dataset reads remain scoped to the authenticated user's documents; profiling and calculations are bounded to 5,000 rows per dataset.


### Conditional table queries and ranking
- Deterministic table analysis can apply explicitly named equality and numeric comparison filters (`=`, `!=`, `>`, `<`, `>=`, `<=`) before aggregate calculations.
- Supports bounded top-N selection (1–50 rows) ranked by an explicitly named numeric column, with filters applied before ranking.
- English and Arabic ranking cues are supported. The ranking column is parsed separately from filter columns; if the ranking column is missing or non-numeric, Astra returns a clear limitation instead of guessing.
- Filters are applied to complete source rows, preserving row alignment. The existing authenticated-user document scope and 5,000-row per-dataset bound remain in force.


### Extended table comparisons
- Ranking supports both top-N and bottom-N requests in English and Arabic, with a named numeric ranking column and explicit ascending/descending behavior.
- Grouped aggregates can compare up to three explicitly named categorical dimensions (for example, average score by city and region); explicit filters are applied before grouping.
- Missing ranking values are kept after valid numeric values in either sort direction, and output remains bounded to 50 ranked rows or 30 group combinations.
