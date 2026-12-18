# Production readiness

Astra AI is still an MVP. A successful build, green unit tests, or a healthy Preview deployment does not establish production readiness.

## Current safeguards and known limitations

- Authenticated API routes scope conversations, tasks, memories, documents, and retrieved chunks to the authenticated user.
- Passwords are hashed with Argon2 and API access uses signed JWTs.
- Uploaded files are limited to PDF, DOCX, TXT, CSV, and XLSX, with a bounded 10 MB read limit. XLSX indexes every non-empty worksheet; retrieval is capped at 5,000 chunks per request.
- RAG retrieval is lexical and can miss paraphrases; citations identify uploaded filenames and PDF pages where available.
- CSV analysis is deterministic descriptive statistics only. It does not execute arbitrary user-supplied code.
- Research, Browser, Email, and Coding modes must not claim live integrations or external actions that are not configured.
- Database tables are currently created at application startup with SQLAlchemy `create_all`; this is not a substitute for versioned migrations.
- The guest-session endpoint can create accounts without a persistent abuse-control mechanism.
- Access tokens do not yet have refresh, rotation, or revocation flows.
- There is no full end-to-end security test suite, load test, or backup/restore drill.

## Required before real users

1. Add Alembic migrations and a tested schema rollout/rollback process.
2. Review authentication lifecycle: email verification, password reset, refresh-token rotation/revocation, session management, and brute-force protections.
3. Add robust rate limits and abuse controls to guest creation, authentication, uploads, and chat.
4. Add request size limits at the hosting edge, secure headers, structured logs, tracing, and audit events.
5. Add explicit least-privilege permissions and approval gates for sensitive external actions.
6. Implement durable job execution, retries, cancellation, and LangGraph checkpointing.
7. Add secure document storage, malware scanning, OCR where required, vector/hybrid retrieval, and citation-quality evaluation.
8. Add a properly isolated sandbox before enabling arbitrary code execution or advanced data-analysis execution.
9. Implement Gmail OAuth and send confirmation before enabling email actions.
10. Add backups, restore drills, dependency scanning, secret rotation, and incident response.
11. Run integration, load, and security tests against production-like infrastructure.
12. Verify current hosting limits, pricing, sleep behavior, persistent storage, and database durability before selecting a plan.

## Deployment policy

- Develop and validate changes in Preview first.
- Do not promote a deployment or merge a pull request until CI passes and the relevant Preview smoke tests pass.
- Keep production environment variables and production domains unchanged during feature development.
- Google Search grounding and other paid provider features must remain disabled until their billing impact is explicitly reviewed.

