# Implementation status

## Present in this repository
- FastAPI service with health and readiness endpoints.
- Registration/login with Argon2 password hashing and JWT bearer tokens.
- User-scoped conversations, messages, memories, and tasks.
- LangGraph supervisor and generic agent response node.
- Gemini LLM adapter.
- Next.js chat interface and same-origin API proxy.
- PostgreSQL Docker Compose setup and Render Blueprint scaffold.
- Basic backend unit tests and CI workflow.

## Not yet implemented
- Specialist agent toolchains and durable LangGraph checkpointing.
- Gmail OAuth and email actions.
- Secure browser automation and code execution sandbox.
- File upload pipeline, vector store, document chunking, retrieval, and citations.
- Data analyst execution sandbox and SQL query policy.
- Background job queue, retries, cancellation, and streaming.
- Workspace/organization tenancy, role-based access control, and billing.
- Full audit trail, rate limiting, abuse controls, observability, and backups.
- End-to-end tests and verified cloud deployment.
