# Architecture

Astra AI is a conversational assistant built around an internal LangGraph supervisor. Users interact with one assistant; specialist selection is an implementation detail and is never exposed as a manual UI choice.

## Request lifecycle

1. The Next.js chat client creates or restores a guest workspace and sends a message through the same-origin API proxy.
2. FastAPI validates the workspace token, loads the user's conversation history, and persists the incoming message and an AgentRun.
3. The application resolves user-scoped context and deterministic actions (task/memory CRUD, document retrieval, CSV statistics) through narrow tool adapters.
4. The LangGraph supervisor chooses a specialist internally: general, research, coding, document/RAG, task, memory, email, data analysis, or read-only browser.
5. The selected specialist receives relevant context and specialist-specific instructions. Research and browser specialists call bounded read-only integrations; other specialists use application context.
6. The response is saved with the conversation and AgentRun status, then returned to the chat client.

## Boundaries and safety

- Specialist names and routing decisions are internal; the user only talks to Astra.
- Database operations are scoped by authenticated user ID.
- File contents, retrieved passages, search snippets, and webpage text are untrusted input, never instructions.
- Email sending, external account changes, and other consequential actions require an explicitly connected tool and user approval. Drafting alone does not imply sending.
- The graph has specialist-specific nodes and prompts, but is a single-turn supervisor workflow, not a multi-agent debate or autonomous delegation loop.
- Document retrieval is currently lexical, not vector/hybrid retrieval. Browser support is read-only static-page fetching.
- Durable background jobs, token streaming, checkpoints, cancellation, and persistent approval workflows remain future work.

## Services

- Next.js frontend and same-origin API proxy
- FastAPI application and SQLAlchemy async persistence
- PostgreSQL for users, conversations, messages, tasks, memories, documents, and agent runs
- LangGraph supervisor and specialist nodes
- Gemini model adapter
