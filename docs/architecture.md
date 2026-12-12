# Architecture

Astra AI is split into a Next.js web client and a FastAPI backend. The web client calls the backend through a same-origin Next.js route proxy. The API uses SQLAlchemy's async engine and PostgreSQL. LangGraph currently supplies a lightweight supervisor that routes user prompts to named agent roles.

## Request flow

1. A user authenticates and receives a signed bearer token.
2. The browser sends a prompt to the API proxy.
3. FastAPI validates the token and resolves the user.
4. A LangGraph supervisor selects an agent role.
5. The LLM adapter invokes Gemini when a key is configured.
6. Conversation messages and run metadata are persisted.

## Important boundaries

The named agents are currently routing roles sharing one generic LLM node, not fully implemented specialist agents. Gmail, browser automation, document ingestion/retrieval, SQL analytics, background execution, and approval workflows require dedicated tools, authorization, and tests before production use.
