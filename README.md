# Astra AI ✦

Astra AI is an AI-powered assistant workspace for research, coding, document Q&A, tasks, personal memory, and CSV analysis. It combines a Next.js frontend, FastAPI backend, LangGraph routing, PostgreSQL, and Google Gemini.

> Astra AI is an actively developed MVP. This README describes implemented functionality and distinguishes it from planned integrations.

## Features

- **Agent routing:** Research, Coding, RAG, Task, Memory, Email, Data Analyst, and Browser roles.
- **Research:** Live text search using DDGS.
- **Document Q&A:** PDF, DOCX, TXT, and CSV upload with text extraction and lexical BM25-style retrieval.
- **Tasks and memory:** Create, list, complete tasks; save, search, list, and delete memories.
- **Coding assistance:** Programming explanations, code examples, and debugging help.
- **CSV analysis:** Descriptive statistics and summaries.
- **Webpage reading:** Read-only extraction from a public static webpage.
- **Workspace:** Guest access, registration, login, and persistent conversation history.
- **Language matching:** Arabic or English responses based on the latest user message.

**Implementation note:** The eight roles are routing destinations in a LangGraph workflow, not eight fully independent autonomous agents. Most roles share a common LLM response node. Task and Memory also have native database actions. RAG currently uses lexical retrieval, not embeddings or a vector database. Email drafting is available, but Gmail access and sending are not connected.

## Architecture

```mermaid
flowchart TD
    U[User] --> FE[Next.js Frontend]
    FE --> PX[API Proxy]
    PX --> API[FastAPI Backend]
    API --> AUTH[Authentication]
    AUTH --> SUP[LangGraph Supervisor]
    SUP --> NATIVE[Task and Memory Actions]
    SUP --> DOCS[Document Retrieval and CSV Analysis]
    SUP --> AGENT[Agent Role Node]
    AGENT --> SEARCH[DDGS Research]
    AGENT --> PAGE[Read-only Page Fetch]
    AGENT --> LLM[Gemini]
    NATIVE --> DB[(PostgreSQL)]
    DOCS --> DB
    API --> DB
    LLM --> API
    API --> FE
```

## Technology Stack

- **Frontend:** Next.js 15, React 18, TypeScript
- **Backend:** Python 3.11, FastAPI, Uvicorn
- **Orchestration:** LangGraph
- **LLM:** Google Gemini through LangChain
- **Database:** PostgreSQL, SQLAlchemy 2, asyncpg
- **Authentication:** JWT, Argon2
- **Documents:** PyPDF, python-docx, CSV utilities
- **Research:** DDGS
- **Runtime:** Docker, Docker Compose

## Requirements

- Python 3.11
- Node.js and npm
- PostgreSQL or Docker Compose
- Google Gemini API key for generated AI responses

## Installation

### Clone the repository

```bash
git clone https://github.com/mostafa0155130120-dotcom/Astra-AI.git
cd Astra-AI
```

### Configure environment variables

```bash
cp .env.example .env
```

Set the values in `.env`. Configure a secure `SECRET_KEY` and `DATABASE_URL`. Add `GOOGLE_API_KEY` and a supported `GEMINI_MODEL` to enable Gemini responses.

Important variables:
- `SECRET_KEY` — JWT signing secret (at least 32 characters in production).
- `DATABASE_URL` — PostgreSQL connection string.
- `GOOGLE_API_KEY` — Gemini API key.
- `GEMINI_MODEL` — Gemini model identifier.
- `CORS_ORIGINS` — Allowed frontend origins.
- `ASTRA_API_URL` — Backend URL used by the frontend proxy.

Never commit real credentials or secrets.

## Run with Docker Compose

```bash
docker compose up --build
```

Open the services:
- **Frontend:** http://localhost:3000
- **FastAPI:** http://localhost:8000
- **Swagger docs:** http://localhost:8000/docs
- **Health:** http://localhost:8000/health
- **Readiness:** http://localhost:8000/ready

Stop services with `docker compose down`. To also delete the local database volume, run `docker compose down -v` (this removes its data).

## Run in Development Mode

Make sure PostgreSQL is running and `DATABASE_URL` is configured.

### Backend

```bash
cd backend
python -m venv .venv
```

Activate the environment:

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
```

```bash
# Linux / macOS
source .venv/bin/activate
```

Install dependencies and start the API:

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

The frontend runs at http://localhost:3000. Set `ASTRA_API_URL` if the backend is not running at the default local address.

## API

Interactive API documentation: http://localhost:8000/docs

Main endpoints:
- `POST /auth/guest` — Create a guest workspace.
- `POST /auth/register` — Register an account.
- `POST /auth/login` — Sign in.
- `POST /chat` — Send a message to Astra.
- `GET /conversations` — List conversations.
- `POST /documents` — Upload and index a document.
- `GET /documents` — List uploaded documents.
- `DELETE /documents/{document_id}` — Delete a document.
- `GET /tasks`, `POST /tasks` — List and create tasks.
- `PATCH /tasks/{task_id}/complete` — Complete a task.
- `GET /memories`, `POST /memories` — List and save memories.

Authenticated endpoints require `Authorization: Bearer <access_token>`.

## Run Tests

Backend:

```bash
cd backend
python -m compileall -q app tests
pytest -q
```

Frontend:

```bash
cd frontend
npm install
npx tsc --noEmit
npm run build
```

## Project Structure

```text
Astra-AI/
├── backend/
│   ├── app/
│   │   ├── agents/       # Routing, research, retrieval, native actions
│   │   ├── core/         # Settings and security
│   │   ├── main.py       # FastAPI application and endpoints
│   │   ├── models.py     # Database models
│   │   ├── schemas.py    # API schemas
│   │   └── llm.py        # Gemini integration
│   ├── tests/
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── app/
│   │   ├── api/          # Backend API proxy
│   │   ├── globals.css
│   │   ├── layout.tsx
│   │   └── page.tsx      # Main chat interface
│   ├── Dockerfile
│   └── package.json
├── docs/
│   ├── architecture.md
│   ├── implementation-status.md
│   └── production-readiness.md
├── .github/workflows/
├── docker-compose.yml
├── render.yaml
└── .env.example
```

## Current Limitations

- Routing is based on keyword and URL matching; autonomous multi-agent delegation is not implemented.
- Retrieval is lexical; vector embeddings, vector search, hybrid retrieval, and reranking are not implemented.
- Scanned PDFs are not processed with OCR.
- Research returns metasearch snippets and does not verify every source page.
- Browser reads one public static page; it does not automate a browser or interact with logged-in websites.
- Email drafting is available, but Gmail access and sending are not connected.
- CSV analysis is limited to descriptive statistics.
- Chat execution is synchronous; durable background jobs and token streaming are not implemented.
- Database migrations and some production-hardening features are pending.

## Roadmap

- Improve intent understanding and agent routing.
- Build specialist agents with explicit tools and safe delegation.
- Add vector and hybrid document retrieval.
- Improve research source inspection and verification.
- Integrate Gmail with OAuth and approval before sending.
- Add secure browser automation.
- Introduce durable workflows, streaming, retries, and execution tracking.
- Improve monitoring, migrations, and production security.

## License

No license file is currently included. All rights are reserved by the copyright holder unless a license is added.
