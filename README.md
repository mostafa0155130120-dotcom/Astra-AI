# Astra AI ✦

A multi-agent AI assistant for students and knowledge workers. Astra combines a Next.js interface, a FastAPI API, PostgreSQL persistence, and a LangGraph supervisor.

## What is included

- **Web app:** responsive Next.js chat interface, account registration/sign-in, guest workspaces, and a same-origin API proxy.
- **API:** bearer-token authentication, conversations, messages, documents, tasks, and personal memories.
- **Agent orchestration:** LangGraph supervisor with Research, Coding, RAG, Task, Memory, Email, Data Analyst, and Browser modes.
- **Task and Memory agents:** database-backed create/list/complete task actions and save/list/search/delete memory actions, scoped to the signed-in user.
- **Document knowledge:** upload text-based PDF, DOCX, TXT, and CSV files (10 MB max); lexical BM25-style retrieval returns filename/page source labels.
- **Data Analyst:** deterministic CSV row counts, numeric descriptive statistics (mean, median, min, max), and categorical frequency summaries.
- **LLM provider:** Gemini integration through `GOOGLE_API_KEY`.
- **Persistence:** SQLAlchemy async models backed by PostgreSQL.
- **Operations:** Docker Compose, Render Blueprint, GitHub Actions CI, and deployment-readiness documentation.

## Quick start

1. Copy `.env.example` to `.env` and set a long random `SECRET_KEY`.
2. Set `GOOGLE_API_KEY` if you want model responses.
3. Start services: `docker compose up --build`.
4. Open the web app at http://localhost:3000 and API docs at http://localhost:8000/docs.

For local development without Docker, install `backend/requirements.txt`, run the API from `backend` with `uvicorn app.main:app --reload`, then install frontend packages and run `npm run dev` from `frontend`.

## API account setup

Register an account with:

```bash
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"you@example.com","password":"a-long-unique-password"}'
```

Use the returned access token in the frontend sign-in form (or send it as `Authorization: Bearer <token>`).

## Deployment

A starter Render Blueprint is provided in `render.yaml`. Review service names, region, database plan, environment variables, and current provider pricing/limits before deploying. Set `GOOGLE_API_KEY` as a secret in the hosting dashboard; never commit credentials.

## Important: MVP, not production-ready

Astra now has working document upload/retrieval, bounded CSV analysis, and database-backed Task/Memory actions, but it is not a fully delivered production product.

- RAG currently uses lexical retrieval, not vector embeddings or hybrid search.
- Scanned PDFs need OCR; XLSX ingestion and advanced data-analysis execution are not implemented.
- Research uses free, keyless DDGS live text search (up to five snippets); search availability depends on external providers and results are leads, not verified page contents. Browser can fetch one public HTTP/HTTPS HTML or text page in read-only mode, with DNS/IP checks, pinned connections, no redirects, a 512 KB response cap, and a 20,000-character text cap; it does not automate a browser.
- Email drafts text only; Gmail OAuth and sending are not configured.
- Coding does not execute arbitrary code in a sandbox.
- Database schema changes are not yet managed by Alembic migrations.
- Rate limiting, account recovery, refresh-token rotation, monitoring, backups, and end-to-end security testing remain required.

Read [implementation status](docs/implementation-status.md), [architecture](docs/architecture.md), and [production readiness](docs/production-readiness.md) before using it with real users.
