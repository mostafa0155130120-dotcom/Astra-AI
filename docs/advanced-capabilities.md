# Astra AI — Advanced capabilities and integration setup

This document distinguishes implemented capabilities from integrations that still require external credentials or infrastructure.

## Implemented in the advanced agents branch

- **Document retrieval:** hybrid lexical ranking using BM25 and TF-IDF cosine similarity, reciprocal-rank fusion, and maximal marginal relevance to reduce near-duplicate excerpts. This is a sparse lexical hybrid retriever, not a neural dense-vector database.
- **Knowledge safety:** retrieval remains scoped to the authenticated user's documents; document text is treated as untrusted input and citations must use supplied filenames/page labels.
- **Data analysis:** deterministic CSV and XLSX profiling, including missing values, duplicate rows, descriptive statistics, categorical frequencies, and pairwise Pearson correlation where valid.
- **Coding:** non-executing Python AST inspection. It never runs arbitrary submitted code.
- **Browser:** bounded, read-only public-page fetch with public-IP validation. It does not log in, click, submit forms, or execute JavaScript.
- **Task and Memory:** workspace-scoped database actions; no cross-user access.

## Integrations that require owner setup

### Gmail

A real Gmail integration requires a Google Cloud project, OAuth consent configuration, a verified redirect URI, and the least-privilege Gmail scopes. Do not put OAuth client secrets in source control or expose them to the frontend. Email sending must require an explicit user confirmation at the point of sending. Until the OAuth flow, encrypted token storage, and send endpoint are configured and tested, Astra Email remains a draft-writing agent only.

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
