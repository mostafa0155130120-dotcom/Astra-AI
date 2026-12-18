# Architecture

Astra is split into a Next.js web client and a FastAPI API. The web client calls the backend through a same-origin Next.js route proxy. The API uses SQLAlchemy's async engine and PostgreSQL. LangGraph supplies a supervisor that routes prompts to eight specialist workflows.

## Request flow

1. A user authenticates and receives a signed bearer token.
2. The browser sends a prompt to the API proxy.
3. FastAPI validates the token and resolves the user.
4. The supervisor honors an explicitly selected agent or routes the message by intent.
5. Task and Memory requests can execute scoped database actions directly. Research, Coding, RAG, Email, Data Analyst, and Browser requests receive specialist instructions and relevant deterministic context/tools.
6. The Gemini adapter generates the final natural-language response when configured.
7. A bounded window of recent messages from the same user-owned conversation is supplied to the agent; follow-up document retrieval also incorporates recent user turns.\n8. Conversation messages and agent-run metadata are persisted.

## Specialist boundaries

- Research uses search snippets as leads, not verified page contents.
- Coding parses supplied Python snippets statically; it never executes untrusted code.
- RAG retrieves only the authenticated user's uploaded document chunks and supplies source labels. PDF, DOCX, TXT, CSV, and XLSX uploads are supported; XLSX ingestion and profiling cover every non-empty worksheet.
- Task and Memory database queries are scoped to the authenticated user.
- Email drafts messages. When Gmail OAuth is configured, a user can connect an account and send from the explicit confirmation form. Refresh tokens are encrypted at rest; the integration requests gmail.send and basic OpenID/email identity scopes only.
- Data Analyst uses bounded deterministic CSV/XLSX profiling rather than arbitrary code execution; XLSX analysis is limited to the active worksheet.
- Browser fetches one public static page in read-only mode with SSRF protections.

The eight specialists share a supervisor, common node implementation, and model adapter. They are distinct workflows, not separate model deployments. Gmail mailbox reading, browser automation, sandboxed code execution, dense vector retrieval, background execution, and approval workflows require additional infrastructure and authorization before they can be enabled.

