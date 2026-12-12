# Production readiness

This codebase is an MVP foundation. A successful container build or a green CI run does not establish production readiness.

## Required before real users
1. Add Alembic migrations; do not rely on create_all at application startup.
2. Review authentication lifecycle, token revocation/rotation, password reset, email verification, and brute-force protections.
3. Add tenant/workspace authorization to every query and enforce it with tests.
4. Add rate limits, request size limits, security headers, structured logs, tracing, and audit events.
5. Implement the specialist tools behind explicit least-privilege permissions and approval gates for sensitive actions.
6. Add durable job execution and graph checkpointing.
7. Implement secure document storage, scanning, retrieval isolation, and citation provenance.
8. Add backups, restore drills, dependency scanning, secret rotation, and incident response.
9. Run integration, load, and security tests against production-like infrastructure.
10. Verify current hosting limits, pricing, sleep behavior, persistent storage, and database durability before selecting a plan.

## Known MVP limitations
- The API currently creates database tables at startup rather than running migrations.
- The agent roles share one generic LLM node.
- The frontend currently supports login and chat only.
- The deployment blueprint uses illustrative service hostnames and a free plan selection that must be reviewed in the hosting dashboard.
- The default API key is optional, so the app can start but cannot generate model answers until configured.
