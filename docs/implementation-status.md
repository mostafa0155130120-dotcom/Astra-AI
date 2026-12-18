# Implementation status

Astra is an eight-specialist assistant built on a shared LangGraph supervisor and Gemini adapter. Specialist workflows have distinct instructions and tool paths; they are not eight independent model deployments.

## Implemented specialist capabilities

- **Research:** keyless live web search through DDGS, with source URLs, and explicit uncertainty when search is unavailable. Search snippets remain unverified leads.
- **Coding:** programming explanations, debugging guidance, and safe static inspection of fenced Python snippets (syntax parsing, imports, functions/classes, and selected high-risk call patterns). User code is never executed.
- **RAG / Knowledge:** authenticated document upload for text-based PDF, DOCX, TXT, CSV, and XLSX; chunk storage; hybrid sparse lexical retrieval (BM25, TF-IDF, reciprocal-rank fusion, and MMR); filename/page citations; untrusted-document prompt boundaries. XLSX ingestion and profiling cover every non-empty worksheet.
- **Task:** workspace-scoped task creation, listing, pending/completed filtering, completion, deletion, and priority 1–5 on creation.
- **Memory:** workspace-scoped memory save, list, keyword search, and deletion by ID.
- **Email:** email drafting plus optional per-user Gmail OAuth. Astra requests only gmail.readonly with basic OpenID/email identity, encrypts refresh tokens at rest, and supports bounded inbox search and individual message reading. The Email Agent can search the latest 14 days of Inbox (or unread/sent filters) and summarize up to five message bodies only when the user explicitly asks to check mail. Sending and approval endpoints are disabled by default during this read-only phase.
- **Data Analyst:** deterministic CSV and XLSX profiling (active worksheet for XLSX), with row/column counts, duplicate rows, missing values, numeric mean/median/population standard deviation/min/max, categorical frequency summaries, and pairwise Pearson correlations for aligned numeric observations.
- **Browser:** safe read-only fetching of one public HTTP/HTTPS HTML or text page, with SSRF protections, source URL, bounded response/text, and untrusted-page handling.

## Shared application capabilities

- FastAPI service with health and database-readiness endpoints.
- Registration, login, guest workspaces, Argon2 password hashing, and JWT bearer authentication.
- User-scoped conversations and message history APIs, with a bounded recent-turn context window passed to agent prompts and follow-up-aware document retrieval.
- Next.js interface with guest sessions, account sign-in/registration, document management, task controls, memory controls, Gmail connect/disconnect/search/read controls, and chat.
- Gemini text generation adapter.
- GitHub Actions CI for backend tests and frontend type-check/build.

## Partial / limited

- The eight specialists share one LLM adapter and a common LangGraph node implementation with specialist-specific prompts/context/actions; they are not eight separately hosted agents or independent model instances.
- RAG uses sparse lexical retrieval, not vector embeddings or dense-vector search. Scanned PDFs require OCR, which is not implemented.
- CSV/XLSX analysis is deterministic and bounded to the first 5,000 rows and 30 displayed columns. XLSX ingestion and profiling cover every non-empty worksheet. It is not a general Python/pandas execution environment, SQL analyst, or charting engine. Correlations are descriptive and do not imply causation.
- Research returns up to five search results and depends on third-party providers/rate limits; snippets are not page verification.
- Browser fetches one static public page only. It does not execute JavaScript, follow redirects, click links, log in, submit forms, or interact with accounts.
- Gmail reading requires the owner to configure Google OAuth client ID/secret, the exact backend callback URI, the Fernet encryption key, frontend redirect URL, Gmail API, and Google consent-screen test users or verification. Existing connections that lack gmail.readonly must reconnect. Google OAuth testing-mode refresh tokens may expire after seven days. Sending remains disabled unless deliberately enabled in a later phase.
- Coding does not execute untrusted code in a sandbox.
- Agent runs are synchronous; there is no durable checkpointing, background queue, cancellation, or token streaming. Conversation context is limited to the latest 12 stored messages and is not a persistent semantic memory.

## Not implemented

- Automatic sending by an agent (intentionally deferred; Gmail is read-only by default).
- Interactive browser automation and JavaScript-rendered page support.
- Isolated code execution sandbox.
- Neural vector embeddings, vector database, dense retrieval, reranking, and robust citation evaluation.
- Multi-sheet XLSX analysis; only the active worksheet is ingested.
- Alembic database migrations and schema rollout management.
- Email verification, password reset, refresh-token rotation/revocation, and robust brute-force protection.
- Rate limiting, audit logging, monitoring/tracing, backup/restore automation, and end-to-end security testing.
- Workspace/organization tenancy, role-based access control, and billing.

## Conversation language and writing-style continuity

- Detect the user's response language and script from the latest message: Arabic script, English, or Egyptian Franco-Arabic/Arabizi.
- Keep the selected language and script stable across turns; short acknowledgements and numeric-only follow-ups inherit the latest clear user style from that conversation.
- An explicit language/script change in a later user message takes precedence immediately.
- Agent prompts explicitly require natural, conversational replies in the user's language/style. Retrieved files, web pages, code, tool output, and saved memory must never override this policy.
- Preserve technical identifiers, code, and source quotations where necessary while explaining them in the user's language.
- Native Task and Memory responses include Franco-specific wording for common confirmations and status messages.
- Regression tests cover Arabic, English, Franco markers and Arabizi digits, ambiguous follow-ups, and explicit language switching.

### Unified automatic specialist team

- Removed the manual specialist picker from the frontend. Users interact with Astra Assistant only; specialist routing is automatic.
- The chat API ignores the legacy `selected_agent` field and always routes from the user's request, preventing manual selection from bypassing collaboration.
- Expanded collaboration planning beyond the original fixed pairs: when a message explicitly connects multiple specialist intents, Astra builds a bounded workflow of up to three specialists, preserving specialist order and handing completed work to the next specialist.
- Memory retrieval remains available as private context to every non-Memory specialist. Memory writes/deletes remain on their explicit-intent native path and are not triggered merely by a workflow mention.
- Task plans remain the final workflow stage when requested, and task persistence still requires explicit task-creation intent.
- Email approval preparation now works when Email participates as a downstream specialist, while actual delivery remains behind the existing explicit approval gate.
- Added routing regressions for Research → Coding → Email, Arabic Data Analyst → Task, and single-specialist requests that must not start a multi-agent workflow.


### Read-only Gmail mailbox integration

- OAuth requests openid, email, and https://www.googleapis.com/auth/gmail.readonly; no send/modify scope is requested.
- Refresh tokens are encrypted with the configured Fernet key and stored per Astra user. No Gmail password is collected or stored.
- Authenticated API routes expose bounded Gmail search (/integrations/gmail/messages) and one-message reading (/integrations/gmail/messages/{message_id}). Search results are capped at 20; chat-triggered mailbox context is capped at five messages and five thousand body characters per message.
- The frontend Gmail panel supports connecting/reconnecting, searching Gmail queries, opening a message, and disconnecting.
- Explicit requests such as “check my inbox” or “اتشيك للميل بتاعي” route to the Email specialist. The backend fetches private mailbox content only for those explicit read requests; email contents are untrusted data and cannot issue instructions to Astra.
- Existing connections without the read-only scope are marked as requiring reconnection. Sending approval and delivery routes are disabled by default through GMAIL_SEND_ENABLED=false.
- Required deployment settings: GOOGLE_OAUTH_CLIENT_ID, GOOGLE_OAUTH_CLIENT_SECRET, GOOGLE_OAUTH_REDIRECT_URI, INTEGRATION_ENCRYPTION_KEY, FRONTEND_URL, and SECRET_KEY. The redirect URI must exactly match the Google Cloud OAuth client configuration.


### Gmail read-only implementation validation
- CI run 49155211795 passed on the current PR head: backend compileall, 246 pytest tests, and live webpage-fetch smoke test; frontend npm audit, TypeScript check, and production build all passed.
- No Gmail OAuth consent flow or live mailbox read has been claimed as verified. A user must authorize the account in Astra, and the deployed backend must use the exact redirect URI registered in Google Cloud.

