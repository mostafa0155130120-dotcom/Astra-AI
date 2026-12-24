# Astra AI ✦

Astra AI is a conversational AI assistant that brings research, coding help, document Q&A, data analysis, tasks, personal memory, and read-only Gmail access into one chat workspace.

The current implementation uses a Next.js frontend, FastAPI backend, LangGraph supervisor, PostgreSQL, and Google Gemini. Users talk to **Astra Assistant**; specialist routing happens internally.

> **Project status (December 2026):** Astra AI is an actively developed MVP. This README is published on `main` for project visibility, but parts of the documented experience describe work currently being developed in open PRs #52 and #53 and are **not yet included in `main`**. The feature branch `feat/auth-and-intent-driven-memory-tasks` contains the documented combined changes. Treat the feature list and setup instructions as a development snapshot, not a claim that every feature is already live or production-ready. Some integrations require provider credentials and end-to-end verification. See [Current capabilities and limitations](#current-capabilities-and-limitations) before deploying.

## Contents

- [What Astra can do](#what-astra-can-do)
- [Architecture](#architecture)
- [Technology stack](#technology-stack)
- [Run Astra locally — easiest method](#run-astra-locally--easiest-method)
- [Run without Docker](#run-without-docker)
- [Environment variables](#environment-variables)
- [Optional Google sign-in](#optional-google-sign-in)
- [Optional Gmail connection](#optional-gmail-connection)
- [Use Astra](#use-astra)
- [API and documentation](#api-and-documentation)
- [Run tests](#run-tests)
- [Project structure](#project-structure)
- [Current capabilities and limitations](#current-capabilities-and-limitations)
- [Troubleshooting](#troubleshooting)

## What Astra can do

- **One conversational assistant:** Astra routes requests to specialist workflows automatically. There is no agent picker that users need to operate.
- **Research:** live web search through DDGS, with source URLs and clear handling of unavailable or weak evidence. Search snippets are leads, not proof that a source page was verified.
- **Document Q&A (RAG):** upload PDF, DOCX, TXT, CSV, and XLSX files; extract and structure text; split it into chunks; retrieve relevant passages; and answer with filename/page references. Uploads are limited to 10 MB each.
- **Hybrid retrieval:** BM25 and sparse TF-IDF retrieval are always available. When a Gemini API key is configured and embedding requests succeed, Gemini dense embeddings are added to the hybrid ranking. Reciprocal-rank fusion, reranking, diversity selection, and nearby-context expansion are used. If embeddings are unavailable, lexical retrieval remains as a fallback.
- **Tasks through chat:** ask Astra to create reminders or plans, list tasks, or mark tasks complete. Task changes are persisted only when the request clearly asks for an action.
- **Personal memory through chat:** explicitly ask Astra to remember, recall, list, or delete information. Relevant saved memories can be retrieved as private context in later conversations. Ordinary messages are not automatically saved as memories.
- **Coding assistance:** programming explanations, debugging guidance, and static inspection of fenced Python snippets. User code is not executed.
- **Data analysis:** deterministic CSV/XLSX profiling, including row/column counts, missing values, duplicates, numeric summaries, category frequencies, and selected correlations.
- **Read-only webpage access:** fetch and summarize one public static webpage with SSRF protections. Astra does not log into sites or click around.
- **Email assistance:** draft emails and, when Gmail is connected, search/read mailbox messages. Gmail sending is disabled by default.
- **Authentication:** email/password registration and login, explicit guest access, and optional Google sign-in when OAuth is configured.
- **Conversation history:** authenticated users can return to their saved conversations.

## Architecture

~~~mermaid
flowchart TD
    U[User] --> FE[Next.js Chat UI]
    FE --> PX[Same-origin API Proxy]
    PX --> API[FastAPI]
    API --> AUTH[JWT Authentication]
    AUTH --> DB[(PostgreSQL)]
    API --> SUP[LangGraph Supervisor]
    SUP --> COORD[Bounded Specialist Coordinator]
    COORD --> R[Research]
    COORD --> C[Coding]
    COORD --> K[Document / RAG]
    COORD --> T[Tasks]
    COORD --> M[Memory]
    COORD --> E[Email]
    COORD --> D[Data Analyst]
    COORD --> B[Read-only Browser]
    K --> RET[Hybrid Retrieval]
    RET --> DB
    RET --> EMB[Optional Gemini Embeddings]
    R --> WEB[DDGS Search]
    E --> G[Google Gmail API - Read Only]
    SUP --> LLM[Gemini Text Generation]
    T --> DB
    M --> DB
    API --> FE
~~~

The specialist workflows share one application and model adapter; they are not eight separately hosted AI models. A bounded coordinator can hand work between relevant specialists for requests that clearly combine multiple jobs. Specialist names and routing details are implementation details, not choices the user has to make.

## Technology stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js 15, React 18, TypeScript |
| Backend | Python, FastAPI, Uvicorn |
| Agent orchestration | LangGraph |
| LLM | Google Gemini via LangChain |
| Database | PostgreSQL, SQLAlchemy 2, asyncpg |
| Authentication | JWT, Argon2 password hashing |
| Document processing | PyPDF, python-docx, openpyxl, CSV utilities |
| Retrieval | BM25, sparse TF-IDF, reciprocal-rank fusion, reranking, MMR; optional Gemini dense embeddings |
| Research | DDGS |
| Gmail | Google OAuth and Gmail API, read-only scope by default |
| Local development | Docker Compose |

## Run Astra locally — easiest method

**Recommended:** use Docker Compose. It starts PostgreSQL, the API, and the frontend together, so you do not need to install Python packages or PostgreSQL manually.

### 1. Install the prerequisites

Install:

- [Git](https://git-scm.com/downloads)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (on Windows, make sure Docker Desktop is running and Linux containers are enabled)

Docker Desktop includes Docker Compose. Open a new terminal after installation.

### 2. Download the project

Open PowerShell, Windows Terminal, macOS Terminal, or a Linux terminal:

~~~bash
git clone https://github.com/mostafa0155130120-dotcom/Astra-AI.git
cd Astra-AI
~~~

If you already cloned the repository, enter its folder and switch to the branch you want to run. The latest in-progress work may live on a feature branch rather than main.

~~~bash
git checkout feat/auth-and-intent-driven-memory-tasks
git pull
~~~

### 3. Create your local environment file

Copy the example file:

**Windows PowerShell**
~~~powershell
Copy-Item .env.example .env
~~~

**macOS / Linux**
~~~bash
cp .env.example .env
~~~

Open the new .env file in your editor. At minimum, replace SECRET_KEY with a random value. To generate one with Python:

~~~bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
~~~

Copy the printed value into SECRET_KEY in .env. Do not publish this value or commit the .env file.

To enable AI-generated answers and semantic document retrieval, add a Google Gemini API key to GOOGLE_API_KEY. You can obtain one from [Google AI Studio](https://aistudio.google.com/apikey). Without a key, the app can start, but Gemini-powered responses and dense embeddings will not work; lexical document retrieval can still be used.

The local Docker Compose setup supplies its own database connection string, so you do not need to create a PostgreSQL database separately.

### 4. Build and start the application

From the repository root, run:

~~~bash
docker compose up --build
~~~

The first run downloads the base images and installs dependencies, so it may take a few minutes. Keep this terminal open while you use Astra.

### 5. Open Astra

Open these addresses in your browser:

| Service | Address |
| --- | --- |
| Astra frontend | http://localhost:3000 |
| FastAPI health | http://localhost:8000/health |
| Backend readiness (includes database check) | http://localhost:8000/ready |
| Interactive API / Swagger | http://localhost:8000/docs |

On the first screen, choose one of these options:

1. **Continue as guest** — start immediately without creating an account.
2. **Create account** — register with an email address and password.
3. **Sign in** — use an existing Astra account.
4. **Continue with Google** — available only after you configure Google OAuth as described below.

Guest access is convenient for trying the app. Create an account if you want a normal account-based sign-in experience. Do not use guest mode for data you need to retain access to.

### 6. Stop Astra

In the terminal running Docker Compose, press Ctrl+C. Then run:

~~~bash
docker compose down
~~~

Your local PostgreSQL data remains in the Docker volume. To delete the database and all local Astra data as well, run:

~~~bash
docker compose down -v
~~~

**Warning:** the -v option permanently deletes the local database volume.

### 7. Start it again later

From the repository root:

~~~bash
docker compose up
~~~

Use --build again after changing dependencies or Docker build configuration.

## Run without Docker

Use this method if you prefer to run the frontend and backend separately. You must have PostgreSQL running locally or provide another PostgreSQL connection string.

### 1. Install prerequisites

- Python 3.11 or newer (the Docker image currently uses Python 3.12).
- Node.js 20 or newer and npm.
- PostgreSQL 16 or a compatible PostgreSQL server.

### 2. Clone the repository and configure the root environment

Follow steps 2 and 3 in the Docker instructions above. Set DATABASE_URL in the root .env to your local PostgreSQL database. For example:

~~~dotenv
DATABASE_URL=postgresql+asyncpg://postgres:YOUR_PASSWORD@localhost:5432/astra_ai
~~~

Create the database named astra_ai in PostgreSQL if it does not already exist.

### 3. Start the backend

Open a terminal in the repository root, then:

**Windows PowerShell**
~~~powershell
cd backend
Copy-Item ..\.env .env
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
~~~

If PowerShell blocks virtual-environment activation, you can allow it for the current terminal only:

~~~powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\Activate.ps1
~~~

**macOS / Linux**
~~~bash
cd backend
cp ../.env .env
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
~~~

Keep this terminal running. The API is available at http://localhost:8000.

### 4. Start the frontend

Open a **second terminal** in the repository root:

**Windows PowerShell**
~~~powershell
cd frontend
Set-Content .env.local "ASTRA_API_URL=http://localhost:8000"
npm install
npm run dev
~~~

**macOS / Linux**
~~~bash
cd frontend
printf "ASTRA_API_URL=http://localhost:8000\n" > .env.local
npm install
npm run dev
~~~

Open http://localhost:3000. Keep both terminals running while you use Astra.

The frontend API proxy reads ASTRA_API_URL on the server side. Do not prefix this variable with NEXT_PUBLIC_.

## Environment variables

The root .env.example file contains the basic local configuration. These are the main settings:

| Variable | Required? | Purpose |
| --- | --- | --- |
| APP_NAME | No | Application display/name setting. |
| APP_ENV | No | Runtime environment; use development locally. |
| DEBUG | No | Debug setting. Keep false unless debugging locally. |
| SECRET_KEY | Yes | Signs Astra access tokens and OAuth state. Use a long random secret; never reuse a public example in production. |
| ACCESS_TOKEN_EXPIRE_MINUTES | No | Lifetime of normal account access tokens; default is 30 minutes. |
| DATABASE_URL | Yes | PostgreSQL connection string. Docker Compose overrides this inside its containers. |
| GOOGLE_API_KEY | Optional, recommended | Gemini text generation and optional dense embeddings. |
| GEMINI_MODEL | No | Gemini text model identifier. |
| EMBEDDING_MODEL | No | Gemini embedding model; default is gemini-embedding-001. |
| EMBEDDING_DIMENSIONS | No | Embedding vector size; default is 768. |
| CORS_ORIGINS | No | Comma-separated allowed frontend origins. |
| ASTRA_API_URL | Frontend runtime | Backend URL used by the Next.js API proxy. For local frontend development, set it in frontend/.env.local. |
| GOOGLE_OAUTH_CLIENT_ID | Optional | Google OAuth client ID for Google sign-in and Gmail connection. |
| GOOGLE_OAUTH_CLIENT_SECRET | Optional | Google OAuth client secret. Keep it private. |
| GOOGLE_OAUTH_REDIRECT_URI | Optional | Exact backend Google callback URL. |
| FRONTEND_URL | Optional | Frontend URL used after the Google OAuth callback. |
| INTEGRATION_ENCRYPTION_KEY | Optional; required for Gmail token storage | Fernet key used to encrypt Gmail refresh tokens at rest. |
| GMAIL_SEND_ENABLED | No | Keep false. Gmail sending is disabled by default. |

### Generate the Gmail encryption key

Only needed if you want to connect Gmail. Generate a Fernet key:

~~~bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
~~~

Put the result in INTEGRATION_ENCRYPTION_KEY. Keep the same key after users have connected Gmail; changing it makes previously encrypted refresh tokens unreadable.

## Optional Google sign-in

Email/password authentication and guest mode do not require Google OAuth. Google sign-in does.

1. Open the [Google Cloud Console](https://console.cloud.google.com/).
2. Create or select a Google Cloud project.
3. Configure the OAuth consent screen. For an app in Testing mode, add the Google accounts that will test the sign-in flow.
4. Create an OAuth Client ID and choose **Web application**.
5. Add this local callback under **Authorized redirect URIs**:

   http://localhost:8000/integrations/gmail/callback

6. Copy the OAuth Client ID and Client Secret into the backend environment:

~~~dotenv
GOOGLE_OAUTH_CLIENT_ID=your-client-id
GOOGLE_OAUTH_CLIENT_SECRET=your-client-secret
GOOGLE_OAUTH_REDIRECT_URI=http://localhost:8000/integrations/gmail/callback
FRONTEND_URL=http://localhost:3000
~~~

7. Restart the backend (or rebuild/restart Docker Compose) so it loads the new values.
8. Open Astra and choose **Continue with Google**.

The callback URL must match the URI registered in Google Cloud exactly, including scheme, hostname, path, and trailing-slash behavior. For a deployed Preview or Production environment, register that environment's actual backend callback URL and configure its environment variables separately. Never copy local credentials or secrets into a public repository.

## Optional Gmail connection

Gmail mailbox access is separate from signing in to Astra.

1. Complete the Google OAuth setup above.
2. In Google Cloud Console, enable the **Gmail API** for the same project.
3. Add the relevant test accounts to the OAuth consent screen if the app is still in Testing mode.
4. Generate and configure INTEGRATION_ENCRYPTION_KEY as described above.
5. Configure the same OAuth client ID, secret, and exact backend callback URL in the environment where Astra is running.
6. Sign in to Astra, then use the Gmail connection controls in the workspace and authorize the Google account.

Astra requests read-only Gmail access. It can search and read mailbox messages when you explicitly ask it to. Gmail sending remains disabled by default; do not assume that drafting an email sends it.

Google OAuth testing-mode refresh tokens can expire according to Google's testing-mode rules. For a public release, review Google's consent-screen and verification requirements before inviting general users.

## Use Astra

Once signed in, use the chat normally. Examples:

~~~text
Research the latest developments in retrieval-augmented generation and cite your sources.

Explain this Python error and suggest a minimal fix.

Upload my lecture PDF and summarize chapter two with page references.

Analyze the attached spreadsheet and explain missing values.

Remind me to submit the database assignment tomorrow.

Make me a study plan for this week.

Remember that I prefer concise explanations.

What do you remember about my study preferences?

Check my Gmail inbox for the latest message from my university.
~~~

For documents, attach or upload a supported file and ask questions about it. Uploaded files and retrieved passages are scoped to the signed-in Astra user.

Tasks and Memory are conversational capabilities: ask Astra directly instead of looking for separate task or memory forms in the chat sidebar. Memory is saved when you explicitly ask Astra to remember something; it is not a promise that every conversation message will be stored.

## API and documentation

After starting the backend, open:

- Swagger UI: http://localhost:8000/docs
- OpenAPI schema: http://localhost:8000/openapi.json
- Health: http://localhost:8000/health
- Readiness: http://localhost:8000/ready

Common endpoints:

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | /auth/guest | Create an anonymous guest workspace. |
| POST | /auth/register | Create an account. |
| POST | /auth/login | Sign in with email and password. |
| GET | /auth/google | Start Google OpenID Connect sign-in. |
| GET | /auth/me | Return the current authenticated user. |
| POST | /chat | Send a chat message. |
| GET | /conversations | List the user's conversations. |
| GET | /conversations/{id}/messages | Read a conversation's messages. |
| POST | /documents | Upload and index a document. |
| GET | /documents | List the user's documents. |
| DELETE | /documents/{id} | Delete an uploaded document. |
| GET / POST | /tasks | List or create tasks through the API. |
| PATCH | /tasks/{id}/complete | Complete a task. |
| GET / POST | /memories | List or save memories through the API. |
| DELETE | /memories/{id} | Delete a memory. |
| GET | /integrations/gmail/messages | Search the connected Gmail mailbox. |
| GET | /integrations/gmail/messages/{message_id} | Read one Gmail message. |

Authenticated endpoints require this HTTP header:

~~~http
Authorization: Bearer YOUR_ACCESS_TOKEN
~~~

Use Swagger's **Authorize** control to test authenticated endpoints. Do not paste a real production token into screenshots, issue reports, or public discussions.

## Run tests

Run commands from the relevant project directory.

### Backend

~~~bash
cd backend
python -m compileall -q app tests
pytest -q
~~~

### Frontend

~~~bash
cd frontend
npm install
npx tsc --noEmit
npm run build
~~~

The GitHub Actions CI workflow runs backend checks and frontend validation/build on pull requests and configured branches. A passing CI run does not replace testing the deployed Preview environment, OAuth callbacks, or real provider credentials.

## Project structure

~~~text
Astra-AI/
├── backend/
│   ├── app/
│   │   ├── agents/          # Supervisor, specialist workflows, research, RAG, tools
│   │   ├── core/            # Configuration and security
│   │   ├── integrations/    # Google OAuth and Gmail integration
│   │   ├── main.py          # FastAPI routes and application lifecycle
│   │   ├── models.py        # SQLAlchemy database models
│   │   ├── schemas.py       # API request/response schemas
│   │   └── llm.py           # Gemini text generation
│   ├── tests/               # Backend unit and integration tests
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── app/
│   │   ├── api/             # Same-origin API proxy
│   │   ├── globals.css
│   │   ├── layout.tsx
│   │   └── page.tsx         # Chat and authentication experience
│   ├── Dockerfile
│   └── package.json
├── docs/                    # Architecture and implementation notes
├── .github/workflows/       # GitHub Actions CI
├── .env.example             # Local environment template
├── docker-compose.yml       # Local PostgreSQL, API, and frontend
└── render.yaml              # Optional Render Blueprint
~~~

## Current capabilities and limitations

Astra is still an MVP. These distinctions are important:

### Implemented in the current code

- Eight specialist workflows behind one conversational interface, with bounded multi-specialist handoffs for clearly combined requests.
- Email/password registration and login, guest sessions, and Google sign-in code (Google OAuth credentials and a live callback test are still required).
- Chat-first task and memory actions, with user-scoped database storage and automatic retrieval of relevant saved memory context.
- PDF, DOCX, TXT, CSV, and XLSX ingestion; structured chunks; page/section metadata; hybrid lexical retrieval; optional Gemini dense embeddings; and document source tracking.
- Research search, static public webpage fetching, deterministic CSV/XLSX profiling, and read-only Gmail integration code.
- CI checks for backend and frontend code.

### Not fully verified or not yet production-ready

- Google sign-in has not been verified end-to-end against a correctly configured deployed Preview environment.
- Live Gmail OAuth and mailbox access require Google Cloud configuration and a real authorized account test.
- Preview deployment availability may be limited by the Vercel account's daily deployment quota. A green CI run alone does not mean a new Preview is live.
- Gemini embeddings depend on GOOGLE_API_KEY, provider availability, and the configured model. Without embeddings, the retriever falls back to lexical methods. Vectors are stored as JSON in PostgreSQL; this is not a dedicated vector database.
- Scanned/image-only PDFs need OCR, which is not included.
- Browser access is read-only and limited to fetching a public static page. It does not run a full interactive browser, log in, click buttons, or submit forms.
- Coding assistance inspects code but does not execute untrusted code in a sandbox.
- Gmail is read-only by default. Email sending is disabled unless a future release deliberately enables and validates its approval flow.
- The app currently uses startup table creation and additive schema adjustments; a complete Alembic migration workflow is still needed.
- Durable background jobs, cancellation, checkpoint recovery, and token streaming are not yet complete.
- Rate limiting, comprehensive audit logging, monitoring/tracing, automated backup/restore, password reset, refresh-token rotation, and full end-to-end security testing remain production-hardening work.
- The specialist workflows share one model adapter and application runtime; they are not separate independently deployed agents.

## Troubleshooting

### Docker command is not recognized

Install Docker Desktop, start it, wait until its engine is running, then reopen the terminal. Check:

~~~bash
docker --version
docker compose version
~~~

### Port 3000, 5432, or 8000 is already in use

Stop the other application using that port, or change the host-side port mapping in docker-compose.yml. Do not change the internal service ports unless you also update the related configuration.

### Frontend opens but says the API is unavailable

Check that the backend container is running:

~~~bash
docker compose ps
docker compose logs backend
~~~

Then open http://localhost:8000/health and http://localhost:8000/ready. The first checks the API process; the second also checks the database connection.

### Database connection fails

Check the database logs:

~~~bash
docker compose logs db
~~~

When using Docker Compose, the backend connects to the service named db. When running without Docker, DATABASE_URL must point to your own PostgreSQL server and the database must already exist.

### Astra answers that the Gemini API key is missing

Check GOOGLE_API_KEY in the root .env file, remove accidental quotation marks or spaces around the value, then restart the services:

~~~bash
docker compose up --build
~~~

Never paste your API key into a GitHub issue or chat.

### Google sign-in says it is not configured or the redirect URI is invalid

Check that GOOGLE_OAUTH_CLIENT_ID, GOOGLE_OAUTH_CLIENT_SECRET, and GOOGLE_OAUTH_REDIRECT_URI are set on the backend. The redirect URI must exactly match the one registered in Google Cloud. Also check FRONTEND_URL and restart the backend after changing environment variables.

### Gmail connection reports an encryption-key error

Set INTEGRATION_ENCRYPTION_KEY to a valid Fernet key. Keep the same key after connecting accounts; do not rotate it casually, because stored refresh tokens were encrypted with it.

### A scanned PDF has no readable text

The current PDF parser extracts embedded text; it does not perform OCR. Use a text-based PDF or OCR the document before uploading it.

### A dependency or build change is not reflected

Rebuild the containers:

~~~bash
docker compose up --build
~~~

For a frontend-only local development session, restart npm run dev after changing frontend environment variables.

## License

No license file is currently included. Unless a LICENSE file is added, all rights remain with the copyright holder.
