# Astra AI ✦

**Astra AI is a multi-agent-style assistant workspace for research, coding help, document Q&A, lightweight data analysis, tasks, and personal notes.** It combines a Next.js interface, a FastAPI backend, PostgreSQL persistence, and a LangGraph-based routing layer.

> **Status:** Astra is an actively developed MVP. This README documents the capabilities currently implemented in the repository, not planned features.

<p align="center"><strong>Next.js 15 · React 18 · TypeScript · FastAPI · Python 3.11 · LangGraph · PostgreSQL · Gemini</strong></p>

---

## Contents
- [Overview](#overview)
- [Current capabilities](#current-capabilities)
- [Agent roles](#agent-roles)
- [Architecture](#architecture)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [API overview](#api-overview)
- [Development and testing](#development-and-testing)
- [Repository structure](#repository-structure)
- [Known limitations](#known-limitations)
- [Roadmap](#roadmap)
- [Security](#security)
- [License](#license)

## Overview

Astra is built around one conversational workspace. Users can ask questions, upload documents, inspect CSV datasets, manage tasks, and save information without switching between separate tools.

The backend routes each chat request to one of eight agent roles. The current supervisor uses lightweight keyword and URL matching, with optional manual role selection in the frontend.

## Current capabilities

### Chat and workspace
- Next.js chat interface with automatic routing and optional manual agent selection.
- Anonymous guest workspaces, account registration, and sign-in.
- Persistent conversations and message history.
- Arabic/English response-language selection based on the latest user message.

### Document knowledge
- Upload PDF, DOCX, TXT, and CSV files (maximum **10 MB per file**).
- Extract text and store document chunks in PostgreSQL.
- Lexical BM25-style retrieval with filename and PDF page source labels.
- List and delete uploaded documents; retrieval is scoped to the current user.

### Tasks and memory
- Create, list, and complete tasks.
- Save, list, search, and delete persistent memory entries.
- Supported natural-language Task/Memory commands execute native database actions.

### Research and webpage reading
- Keyless live text search through the open-source DDGS metasearch library.
- Up to five snippets for freshness-oriented queries.
- Read one public static HTML or text webpage in read-only mode.
- Page fetching validates public IP destinations, pins connections, rejects redirects, and applies request/response limits.

### CSV analysis
- Deterministic row and column counts.
- Numeric mean, median, minimum, and maximum.
- Categorical frequency summaries.
- Bounded summary of up to 5,000 data rows and 30 columns.

## Agent roles

| Role | Current responsibility |
| --- | --- |
| **Research** | Runs live text search when current information is requested. |
| **Coding** | Generates code, explains programming concepts, and helps debug errors. |
| **RAG** | Retrieves relevant passages from uploaded documents and answers with source labels. |
| **Task** | Creates, lists, and completes database-backed tasks. |
| **Memory** | Saves, lists, and searches information in the current workspace. |
| **Email** | Drafts and improves email text; Gmail access and sending are not connected. |
| **Data Analyst** | Produces bounded descriptive statistics from uploaded CSV files. |
| **Browser** | Fetches and reads one public HTML/text page without browser automation. |

**Implementation detail:** these are routing roles in a lightweight LangGraph graph, not eight fully independent autonomous agents. Most roles share a generic LLM response node with role-specific instructions. Task and Memory also support native database actions. Autonomous multi-agent delegation and specialist tool loops are not implemented yet.

## Architecture

```mermaid
flowchart TD
    U[User] --> FE[Next.js workspace]
    FE --> PX[Same-origin API proxy]
    PX --> API[FastAPI]
    API --> AUTH[JWT authentication]
    AUTH --> SUP[LangGraph supervisor]
    SUP --> NATIVE[Task and Memory actions]
    SUP --> DOCS[Document retrieval and CSV analysis]
    SUP --> ROLE[Agent role node]
    ROLE --> SEARCH[DDGS live search]
    ROLE --> PAGE[Safe read-only page fetch]
    ROLE --> LLM[Gemini adapter]
    NATIVE --> DB[(PostgreSQL)]
    DOCS --> DB
    API --> DB
    LLM --> API
    API --> FE
```

### Technology stack

| Layer | Technologies |
| --- | --- |
| Frontend | Next.js 15, React 18, TypeScript |
| Backend | Python 3.11, FastAPI, Uvicorn |
| Orchestration | LangGraph |
| LLM | LangChain Google GenAI, Gemini |
| Database | PostgreSQL, SQLAlchemy 2, asyncpg |
| Authentication | JWT, Argon2 password hashing |
| Documents | PyPDF, python-docx, Python CSV utilities |
| Research | DDGS |
| Runtime / CI | Docker, Docker Compose, GitHub Actions, pytest |

## Getting started

### Prerequisites
- Docker and Docker Compose.
- A Google Gemini API key for generated AI responses (optional for starting services, required for LLM responses).

### Run with Docker Compose

1. Clone the repository:

   ```bash
   git clone https://github.com/mostafa0155130120-dotcom/Astra-AI.git
   cd Astra-AI
   ```

2. Create the environment file:

   ```bash
   cp .env.example .env
   ```

3. Edit `.env`: set a strong, unique `SECRET_KEY`; add `GOOGLE_API_KEY` for Gemini; and ensure `GEMINI_MODEL` is available to your API key.

4. Build and start:

   ```bash
   docker compose up --build
   ```

5. Open:

   | Service | URL |
   | --- | --- |
   | Web app | http://localhost:3000 |
   | API health | http://localhost:8000/health |
   | API readiness | http://localhost:8000/ready |
   | Interactive API docs | http://localhost:8000/docs |

Stop the services with `docker compose down`. To also delete the local database volume and its data, run `docker compose down -v`.

### Run without Docker

Start PostgreSQL separately and configure `DATABASE_URL` in `.env`.

**Backend** (from the repository root):

```bash
cd backend
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload
```

**Frontend** (in a second terminal):

```bash
cd frontend
npm install
npm run dev
```

The API runs at http://localhost:8000 and the web app at http://localhost:3000. The frontend proxy defaults to `http://localhost:8000`; set `ASTRA_API_URL` if the backend runs elsewhere.

## Configuration

| Variable | Purpose | Notes |
| --- | --- | --- |
| `APP_NAME` | API application name | Defaults to Astra AI. |
| `APP_ENV` | Runtime environment | Use `production` for production validation. |
| `DEBUG` | Debug flag | Defaults to false. |
| `SECRET_KEY` | JWT signing secret | Production requires at least 32 characters. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Standard access-token lifetime | Defaults to 30 minutes; guest tokens are issued for 24 hours. |
| `DATABASE_URL` | PostgreSQL connection URL | Backend uses asyncpg. |
| `GOOGLE_API_KEY` | Gemini credential | Required for LLM-generated responses. |
| `GEMINI_MODEL` | Gemini model identifier | Must be available to the configured key. |
| `CORS_ORIGINS` | Comma-separated allowed origins | Use explicit origins; wildcard is rejected in production. |
| `ASTRA_API_URL` | Frontend-to-backend API URL | Used by the Next.js route proxy. |

Never commit real credentials or secrets.

## Using Astra

The frontend attempts to create or resume a guest workspace automatically. Users can also register or sign in. Use **Auto** to let the current router choose a role, or select one manually.

Example prompts:
- “Find the latest developments in open-source AI.”
- “Explain this Python error and suggest a fix.”
- “Summarize the PDF I uploaded.”
- “Add task: review my database lecture.”
- “List my tasks.”
- “Remember that my project is called Astra AI.”
- “Analyze the CSV I uploaded.”
- “Read this page: https://example.com”

Upload PDF, DOCX, TXT, or CSV files from the document panel. Scanned PDFs are not OCR-processed and may be rejected when no text can be extracted. Task and memory records are scoped to the current workspace.

## API overview

Interactive OpenAPI documentation is available at `/docs`.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/health` | Basic service health |
| GET | `/ready` | Database readiness check |
| POST | `/auth/guest` | Create anonymous workspace |
| POST | `/auth/register` | Register an account |
| POST | `/auth/login` | Sign in |
| GET | `/auth/me` | Current authenticated user |
| POST | `/chat` | Send a message and receive a response |
| GET | `/conversations` | List conversations |
| GET | `/conversations/{conversation_id}/messages` | Read conversation messages |
| POST | `/documents` | Upload and index a document |
| GET | `/documents` | List documents |
| DELETE | `/documents/{document_id}` | Delete a document and its chunks |
| GET | `/tasks` | List tasks |
| POST | `/tasks` | Create a task |
| PATCH | `/tasks/{task_id}/complete` | Complete a task |
| GET | `/memories` | List saved memories |
| POST | `/memories` | Save a memory |
| DELETE | `/memories/{memory_id}` | Delete a memory |

Authenticated endpoints expect `Authorization: Bearer <access_token>`.

Example chat request:

```bash
curl -X POST http://localhost:8000/chat \
  -H "Authorization: Bearer <access_token>" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Explain how RAG works",
    "selected_agent": "auto"
  }'
```

Supported `selected_agent` values: `auto`, `research`, `coding`, `rag`, `task`, `memory`, `email`, `data_analyst`, and `browser`.

## Development and testing

Backend checks:

```bash
cd backend
python -m compileall -q app tests
pytest -q
```

Frontend checks:

```bash
cd frontend
npm install
npx tsc --noEmit
npm run build
```

Tests cover routing/language detection, native Task/Memory actions, retrieval, CSV statistics, research-result normalization, safe page fetching, and authentication primitives. CI also includes a live public webpage-fetch smoke test, which depends on external network availability.

## Repository structure

```text
Astra-AI/
├── backend/
│   ├── app/
│   │   ├── agents/          # Routing, research, page fetch, retrieval, CSV analysis, native actions
│   │   ├── core/            # Settings and authentication/security
│   │   ├── main.py          # FastAPI application and endpoints
│   │   ├── models.py        # SQLAlchemy models
│   │   ├── schemas.py       # Request/response schemas
│   │   └── llm.py           # Gemini adapter
│   ├── tests/
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── app/
│   │   ├── api/             # Same-origin API proxy
│   │   ├── globals.css
│   │   ├── layout.tsx
│   │   └── page.tsx         # Main chat workspace
│   ├── Dockerfile
│   └── package.json
├── docs/
│   ├── architecture.md
│   ├── implementation-status.md
│   └── production-readiness.md
├── .github/workflows/ci.yml
├── docker-compose.yml
├── render.yaml
└── .env.example
```

## Known limitations

Astra is an MVP foundation, not a production-ready general-purpose agent platform.

- **Orchestration:** routing is keyword/URL based. Roles mostly share one generic LLM node; autonomous delegation and specialist tool loops are not implemented.
- **RAG:** retrieval is lexical BM25-style ranking. Embeddings, vector database, hybrid retrieval, reranking, and citation evaluation are not implemented.
- **PDFs:** text extraction only; scanned documents require OCR.
- **Research:** up to five metasearch snippets are returned. They are leads, not verified page contents; availability depends on external providers and network conditions.
- **Browser:** reads one public static HTML/text page. It does not execute JavaScript, automate a browser, click controls, log in, or submit forms.
- **Email:** drafting only; Gmail OAuth, mailbox access, and sending are not implemented.
- **Coding:** code generation and explanation only; arbitrary code is not run in an isolated sandbox.
- **Data analysis:** descriptive CSV statistics only. XLSX ingestion, general Python execution, SQL analytics, and chart generation are not implemented.
- **Execution:** chat is synchronous; durable jobs, checkpointing, cancellation, retries, and token streaming are not implemented.
- **Database lifecycle:** tables are created at application startup; Alembic migrations are not configured.
- **Operations/security:** password recovery, email verification, refresh-token rotation/revocation, robust rate limits, monitoring, automated backups, and full end-to-end security testing remain outstanding.

See [Implementation Status](docs/implementation-status.md) and [Production Readiness](docs/production-readiness.md) for more detail.

## Roadmap

These are development directions, not existing features:
- Improve intent understanding beyond keyword routing.
- Evolve roles into focused specialists with explicit, tested tools and safe delegation.
- Add vector/hybrid document retrieval and stronger source attribution.
- Add durable execution, streaming, retries, and checkpointed workflows.
- Integrate Gmail through OAuth with explicit send confirmation.
- Add secure browser automation with permission boundaries.
- Add isolated code execution and richer data-analysis workflows.
- Strengthen account lifecycle, migrations, observability, rate limits, and recovery.

## Security

- Keep secrets in environment variables or a secret manager; never commit them.
- Use a unique production `SECRET_KEY` of at least 32 characters.
- Configure explicit CORS origins.
- Treat uploaded files, retrieved passages, search snippets, and webpage content as untrusted input.
- The page reader applies SSRF-conscious destination checks and is intentionally read-only, but it is not a substitute for a security review.
- Do not use this MVP with sensitive or business-critical data until the hardening items in [Production Readiness](docs/production-readiness.md) are addressed.

## License

No license file is currently included in this repository. Unless and until a license is added, all rights are reserved by the copyright holder.
