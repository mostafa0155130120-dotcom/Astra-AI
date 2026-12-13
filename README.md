# Astra AI ✦

A multi-agent AI assistant for students and knowledge workers. Astra combines a Next.js web client, FastAPI API, PostgreSQL persistence, and a LangGraph supervisor.

## Eight specialist agents

- **Research:** live web discovery with source URLs and transparent search limitations.
- **Coding:** programming help, debugging, and safe static Python snippet inspection (no arbitrary code execution).
- **RAG / Knowledge:** user-uploaded PDF, DOCX, TXT, and CSV retrieval with filename/page citations.
- **Task:** create, list, filter, complete, and delete workspace tasks; set priority when creating.
- **Memory:** save, list, search, and delete user-scoped workspace memories.
- **Email:** produce polished, ready-to-send email drafts; Gmail mailbox access and sending are not enabled.
- **Data Analyst:** deterministic CSV profiling, missing/duplicate checks, numeric and categorical summaries, and descriptive correlations.
- **Browser:** safe read-only fetching and analysis of one public static webpage.

The agents have distinct instructions and tool paths, but share a LangGraph supervisor and Gemini model adapter. They are not eight independent model deployments.

## Application features

- Responsive Next.js chat interface, account registration/sign-in, guest workspaces, and same-origin API proxy.
- FastAPI bearer-token authentication and user-scoped conversations.
- SQLAlchemy async models backed by PostgreSQL.
- Document upload and lexical BM25-style retrieval.
- GitHub Actions CI, Docker Compose, and a Render Blueprint starter.

## Quick start

1. Copy .env.example to .env and set a long random SECRET_KEY.
2. Set GOOGLE_API_KEY to enable Gemini responses.
3. Start services: docker compose up --build.
4. Open the web app at http://localhost:3000 and API docs at http://localhost:8000/docs.

For local development without Docker, install backend/requirements.txt, run the API from backend with uvicorn app.main:app --reload, then install frontend packages and run npm run dev from frontend.

## Important limitations

Astra is an evolving MVP, not yet a production-ready general-purpose autonomous agent platform.

- RAG currently uses lexical retrieval, not vector/hybrid search. Scanned PDFs need OCR.
- Data analysis is bounded deterministic CSV profiling, not arbitrary pandas/Python or SQL execution; XLSX is not supported.
- Research snippets are unverified leads and search availability depends on external providers.
- Browser supports one static public page and does not automate a real browser.
- Email drafts only; Gmail OAuth and sending are not configured.
- Coding performs static inspection only and does not run code in a sandbox.
- Agent execution is synchronous; durable jobs, retries, cancellation, and streaming are not implemented.
- Database schema changes are not yet managed by Alembic migrations; rate limiting, account recovery, monitoring, and backup/restore processes remain required.

Read docs/implementation-status.md, docs/architecture.md, and docs/production-readiness.md before using Astra with real users. Never commit credentials; configure secrets in the hosting environment.
