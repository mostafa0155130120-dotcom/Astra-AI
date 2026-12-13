# Implementation status

Astra is an eight-specialist assistant built on a shared LangGraph supervisor and Gemini adapter. Specialist workflows have distinct instructions and tool paths; they are not eight independent model deployments.

## Implemented specialist capabilities

- **Research:** keyless live web search through DDGS, with the RSS/news fallback path, source URLs, and explicit uncertainty when search is unavailable. Search snippets remain unverified leads.
- **Coding:** programming explanations, debugging guidance, and safe static inspection of fenced Python snippets (syntax parsing, imports, functions/classes, and selected high-risk call patterns). User code is never executed.
- **RAG / Knowledge:** authenticated document upload for text-based PDF, DOCX, TXT, and CSV; chunk storage; BM25-style lexical retrieval; filename/page citations; untrusted-document prompt boundaries.
- **Task:** workspace-scoped task creation, listing, pending/completed filtering, completion, deletion, and priority 1–5 on creation.
- **Memory:** workspace-scoped memory save, list, keyword search, and deletion by ID.
- **Email:** ready-to-send email drafting with subject/body/tone guidance and placeholders for missing details. No mailbox access or sending is claimed.
- **Data Analyst:** deterministic CSV profiling with row/column counts, duplicate rows, missing values, numeric mean/median/population standard deviation/min/max, categorical frequency summaries, and pairwise Pearson correlations for aligned numeric observations.
- **Browser:** safe read-only fetching of one public HTTP/HTTPS HTML or text page, with SSRF protections, source URL, bounded response/text, and untrusted-page handling.

## Shared application capabilities

- FastAPI service with health and database-readiness endpoints.
- Registration, login, guest workspaces, Argon2 password hashing, and JWT bearer authentication.
- User-scoped conversations and message history APIs.
- Next.js interface with guest sessions, account sign-in/registration, document management, task controls, memory controls, and chat.
- Gemini text generation adapter.
- GitHub Actions CI for backend tests and frontend type-check/build.

## Partial / limited

- The eight specialists share one LLM adapter and a common LangGraph node implementation with specialist-specific prompts/context/actions; they are not eight separately hosted agents or independent model instances.
- RAG uses lexical retrieval, not vector embeddings or hybrid vector search. Scanned PDFs require OCR, which is not implemented.
- CSV analysis is deterministic and bounded to the first 5,000 rows and 30 displayed columns. It is not a general Python/pandas execution environment, SQL analyst, or charting engine. Correlations are descriptive and do not imply causation.
- Research returns up to five search results and depends on third-party providers/rate limits; snippets are not page verification.
- Browser fetches one static public page only. It does not execute JavaScript, follow redirects, click links, log in, submit forms, or interact with accounts.
- Email can draft text but cannot connect to or send through Gmail.
- Coding does not execute untrusted code in a sandbox.
- Agent runs are synchronous; there is no durable checkpointing, background queue, cancellation, or token streaming.

## Not implemented

- Gmail OAuth, mailbox access, and sending with explicit user confirmation.
- Interactive browser automation and JavaScript-rendered page support.
- Isolated code execution sandbox.
- Vector embeddings, vector database, hybrid retrieval, reranking, and robust citation evaluation.
- XLSX ingestion and advanced data-analysis execution.
- Alembic database migrations and schema rollout management.
- Email verification, password reset, refresh-token rotation/revocation, and robust brute-force protection.
- Rate limiting, audit logging, monitoring/tracing, backup/restore automation, and end-to-end security testing.
- Workspace/organization tenancy, role-based access control, and billing.
