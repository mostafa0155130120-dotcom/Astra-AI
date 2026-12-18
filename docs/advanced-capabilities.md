# Astra AI — Advanced capabilities and integration setup

This document distinguishes implemented capabilities from integrations that still require external credentials or infrastructure.

## Implemented in the advanced agents branch

- **Document retrieval:** hybrid lexical ranking using BM25 and TF-IDF cosine similarity, reciprocal-rank fusion, and maximal marginal relevance to reduce near-duplicate excerpts. Short follow-up questions are expanded with recent user turns from the same conversation. This remains a sparse lexical hybrid retriever, not a neural dense-vector database.
- **Knowledge safety:** retrieval remains scoped to the authenticated user's documents; document text is treated as untrusted input and citations must use supplied filenames/page labels.
- **Data analysis:** deterministic CSV and multi-worksheet XLSX profiling, including missing values, duplicate rows, descriptive statistics, categorical frequencies, and pairwise Pearson correlation where valid.
- **Coding:** non-executing Python AST inspection. It never runs arbitrary submitted code.
- **Browser:** bounded, read-only public-page fetch with public-IP validation. It does not log in, click, submit forms, or execute JavaScript.
- **Task and Memory:** workspace-scoped database actions; no cross-user access.

## Integrations that require owner setup

### Gmail

The backend now includes a per-user Gmail OAuth connection flow, encrypted refresh-token storage, connection status/disconnect endpoints, and an explicit send endpoint. It requests only `gmail.send` plus basic OpenID/email identity scopes; it does not request mailbox read access. Agent-generated email content is never sent automatically.

Owner setup is still required:
1. Create/configure a Google Cloud project and OAuth consent screen.
2. Create a Web OAuth client and add the exact backend callback URI: `https://YOUR_API_HOST/integrations/gmail/callback`.
3. Configure these backend environment variables: `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `GOOGLE_OAUTH_REDIRECT_URI`, and `INTEGRATION_ENCRYPTION_KEY`.
4. Generate the encryption key with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Store it as a server-side secret; never expose it to the frontend or commit it.
5. The authenticated frontend should call `POST /integrations/gmail/connect`, send the browser to the returned `authorization_url`, then check `GET /integrations/gmail/status`. Send only after an explicit user click via `POST /integrations/gmail/send`; disconnect with `DELETE /integrations/gmail`.

Do not put OAuth client secrets in source control or expose them to the frontend. Google may require consent-screen publishing/verification depending on the users and scopes. Until the owner configures valid credentials and a redirect URI, the connection endpoint intentionally returns a configuration error.

### Isolated code execution

Do not execute user code inside the FastAPI process or its deployment container. A production runner must use a separate sandbox provider or hardened isolated workers with CPU, memory, wall-clock, filesystem, network, and output limits. It must have no application/database credentials. A provider API key and deployment-level policy are required before execution can be enabled.

### Interactive browser automation

The current Browser agent only fetches one public page. Interactive automation requires a dedicated remote browser service, per-session isolation, strict domain allowlists, secret isolation, user-visible action confirmation, and protection against prompt injection. Do not reuse the API server's process as a browser sandbox.

### Dense vector search

The current retriever is a hybrid sparse retriever. A true dense retriever needs an embedding provider, vector storage, backfill/re-embedding jobs, per-user/document filters, and a rollback plan. Do not silently change embedding dimensions or mix vectors from different embedding models.

## Deployment safety

- Keep provider secrets in deployment environment variables, never in Git.
- Configure and test integrations in a non-production environment first.
- Run backend and frontend CI before merging.
- No production deployment is performed by this branch's changes.

