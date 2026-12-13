# Implementation status

This repository is a functional MVP foundation. The following status distinguishes working application features from integrations that are still placeholders.

## Implemented

- FastAPI service with health and database-readiness endpoints.
- Registration, login, guest workspaces, Argon2 password hashing, and JWT bearer authentication.
- User-scoped conversations and message history APIs.
- Task CRUD basics: create, list, and complete tasks, including natural-language Task agent actions.
- Persistent memories: save, list, search, and delete, including natural-language Memory agent actions.
- Document upload for text-based PDF, DOCX, TXT, and CSV files (10 MB maximum).
- Document chunk storage and lexical BM25-style retrieval with filename/page source labels.
- CSV descriptive analysis with deterministic row counts, numeric mean/median/min/max, and categorical frequency summaries.
- LangGraph supervisor with eight agent modes and response-language selection based on the latest user message.
- Next.js interface with guest sessions, account sign-in/registration, document management, task controls, memory controls, and chat.
- Gemini text generation adapter.
- GitHub Actions CI for backend tests and frontend type-check/build.
- Preview deployments configured separately from production.

## Partial / limited

- RAG uses lexical retrieval, not vector embeddings or a hybrid vector search pipeline.
- PDF extraction is text-only; scanned PDFs require OCR, which is not implemented.
- CSV analysis is descriptive and bounded; it is not a general Python/pandas execution environment, SQL analyst, or charting engine.
- Research performs keyless live text search through the open-source DDGS metasearch library; results are limited to five unverified snippets and can be unavailable due to provider rate limits or network restrictions.
- Browser can fetch one public HTTP/HTTPS HTML or text page in read-only mode. The fetcher rejects non-public IP destinations and credential URLs, pins the connection to a validated public IP, refuses redirects, accepts only standard HTTP/HTTPS ports, and applies connection/time/response/text limits. It does not run JavaScript or automate a browser.
- Email can draft text but cannot connect to or send through Gmail.
- Coding generates and explains code but does not execute untrusted code in a sandbox.
- Agent runs are synchronous; there is no durable checkpointing, background queue, cancellation, or token streaming.

## Not implemented

- Gmail OAuth, mailbox access, and sending with explicit user confirmation.
- Interactive browser automation, JavaScript-rendered page support, and domain-specific allowlists. The current safe fetcher is intentionally limited to static HTML/text pages.
- Isolated code execution sandbox.
- Vector embeddings, vector database, hybrid retrieval, reranking, and robust citation evaluation.
- XLSX ingestion and advanced data-analysis execution.
- Alembic database migrations and schema rollout management.
- Email verification, password reset, refresh-token rotation/revocation, and robust brute-force protection.
- Rate limiting, audit logging, monitoring/tracing, backup/restore automation, and end-to-end security testing.
- Workspace/organization tenancy, role-based access control, and billing.
