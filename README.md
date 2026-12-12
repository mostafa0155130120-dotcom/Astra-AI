# Astra AI

A multi-user AI assistant starter built around a FastAPI backend, a Next.js web interface, and a LangGraph agent supervisor.

## Current scope

The starter includes:
- FastAPI API with JWT authentication.
- SQLAlchemy data models for users, workspaces, conversations, runs, memories, documents, tasks, and approvals.
- LangGraph routing scaffold for Research, Coding, RAG, Task, Personal Memory, Email, Data Analyst, and Browser agents.
- Gemini provider integration (requires an API key).
- Next.js responsive web UI.
- PostgreSQL/pgvector Docker Compose setup.
- Render Blueprint and GitHub Actions CI scaffold.

## Status

This repository is being initialized. The current implementation is an MVP foundation, **not yet production-ready**. External integrations, hardened authorization, durable background execution, complete retrieval pipelines, browser automation, sandboxed code execution, and end-to-end deployment validation remain to be completed.

See [production readiness](docs/production-readiness.md) and [implementation status](docs/implementation-status.md) once the application source is uploaded.

## Local development

1. Copy `.env.example` to `.env` and configure secrets.
2. Start PostgreSQL with `docker compose up -d db`.
3. Install backend dependencies from `backend/requirements.txt`.
4. Start the API with `uvicorn app.main:app --reload` from `backend`.
5. Install frontend dependencies from `frontend/package.json` and run the Next.js development server.

Never commit real API keys, passwords, OAuth client secrets, or production database URLs.
