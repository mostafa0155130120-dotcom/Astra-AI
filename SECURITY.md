# Security Policy

## Reporting a vulnerability

Do not disclose security vulnerabilities publicly. Contact the repository maintainer privately with a description, reproduction steps, and potential impact.

## Secret handling

- Never commit `.env` files, API keys, OAuth secrets, JWT signing keys, or production database credentials.
- Rotate any credential that may have been exposed.
- Use separate credentials for development and production.

## Deployment status

This repository is an MVP starter and must not be treated as production-hardened until authentication, authorization, tenant isolation, rate limiting, audit logging, secret management, dependency scanning, and end-to-end tests have been reviewed.

