# Astra AI ✦

A multi-agent AI assistant foundation for students and knowledge workers. Astra combines a Next.js interface, a FastAPI API, PostgreSQL persistence, and a LangGraph supervisor.

## What is included

- **Web app:** responsive Next.js chat interface and same-origin API proxy.
- **API:** FastAPI registration/login, bearer-token authentication, conversations, messages, tasks, and personal memories.
- **Agent orchestration:** LangGraph supervisor routing across Research, Coding, RAG, Task, Memory, Email, Data Analyst, and Browser roles.
- **LLM provider:** optional Gemini integration through `GOOGLE_API_KEY`.
- **Persistence:** SQLAlchemy async models backed by PostgreSQL.
- **Operations:** Docker Compose, container files, Render Blueprint, GitHub Actions CI, and a production-readiness checklist.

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

Use the returned access token in the frontend sign-in flow (or send it as `Authorization: Bearer <token>`).

## Deployment

A starter Render Blueprint is provided in `render.yaml`. Review service names, region, database plan, environment variables, and current provider pricing/limits before deploying. Set `GOOGLE_API_KEY` as a secret in the hosting dashboard; never commit credentials.

## Important: MVP, not production-ready

This repository is an initial working foundation, not a fully delivered production product. The agent roles currently share a generic LLM node. Gmail OAuth, actual browser automation, secure code execution, document ingestion/vector retrieval, specialist data analysis, durable background jobs, streaming, full tenant/workspace isolation, migrations, rate limiting, monitoring, and end-to-end security testing remain to be implemented.

Read [implementation status](docs/implementation-status.md), [architecture](docs/architecture.md), and [production readiness](docs/production-readiness.md) before using it with real users.
