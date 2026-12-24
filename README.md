# Astra AI ✦

### One conversation. Multiple AI capabilities. One intelligent assistant.

Astra AI is a multi-agent AI assistant designed to bring research, coding, document intelligence, data analysis, and personal productivity into one coherent conversational experience.

Instead of asking users to choose tools or navigate between specialized bots, Astra aims to understand the intent behind a request, coordinate the right capabilities, and return one clear, useful response.

<p align="center">
  <strong>Ask naturally. Astra figures out how to help.</strong>
</p>

---

## The idea

Most AI tools solve one part of a workflow: searching for information, understanding documents, writing code, analyzing data, or organizing tasks.

Astra brings these capabilities together behind a single assistant.

A user can ask a question, provide a document, request research, or describe a task in natural language. The system interprets the request and delegates work to the relevant specialist workflows behind the scenes. The user stays in one conversation instead of managing the underlying tools.

## What makes Astra different

- **A unified assistant experience** — one conversational entry point rather than a collection of disconnected tools.
- **Intent-driven orchestration** — specialist capabilities are selected internally according to the user's request.
- **Grounded document answers** — retrieval-augmented generation (RAG) connects responses to relevant passages from uploaded files.
- **Research with sources** — web research is designed to bring external evidence into the conversation, not just generate unsupported summaries.
- **Action-aware productivity** — tasks and personal memory are handled through natural language, with explicit intent guiding persistent changes.
- **A modular foundation** — capabilities are organized as specialist workflows that can evolve without changing how users interact with Astra.

## Core capabilities

| Area | What Astra is being built to do |
| --- | --- |
| Research | Search for information, inspect accessible public pages, and present source-aware findings. |
| Document intelligence | Process supported files, retrieve relevant passages, and answer questions with document references. |
| Coding | Explain code, investigate errors, and help develop solutions. |
| Data analysis | Explore tabular data and produce useful statistical summaries. |
| Tasks | Create and manage reminders and plans through conversation. |
| Personal memory | Save and recall information when the user explicitly asks. |
| Email | Connect to Gmail for mailbox search and reading, subject to configured permissions. |
| Browser access | Retrieve content from accessible public webpages. |

These are product capabilities under active development. Availability depends on the code branch, configuration, and connected provider credentials; see [Project status](#project-status).

## How it works

Astra is designed around a conversational orchestration layer. The frontend sends a request to the backend, where the assistant interprets intent and coordinates the relevant specialist workflows. Shared services handle model access, persistence, retrieval, and external integrations.

```mermaid
flowchart TD
    U[User] --> UI[Conversational Interface]
    UI --> API[Backend API]
    API --> S[Assistant Orchestrator]
    S --> R[Research]
    S --> DOC[Document Intelligence / RAG]
    S --> CODE[Coding]
    S --> DATA[Data Analysis]
    S --> TASK[Tasks]
    S --> MEM[Personal Memory]
    S --> EMAIL[Email]
    S --> WEB[Web Access]
    R --> EXT[External Sources]
    DOC --> RET[Retrieval Pipeline]
    RET --> DB[(PostgreSQL)]
    TASK --> DB
    MEM --> DB
    S --> LLM[LLM Provider]
    S --> API
    API --> UI
```

The specialist workflows are coordinated parts of one application, not a set of separately hosted models. The architecture is intended to keep orchestration and integrations behind the assistant experience.

## Technology

| Layer | Main technologies |
| --- | --- |
| Frontend | Next.js, React, TypeScript |
| Backend | Python, FastAPI |
| Agent orchestration | LangGraph |
| Language model | Google Gemini |
| Persistence | PostgreSQL, SQLAlchemy |
| Retrieval | BM25, sparse TF-IDF, hybrid ranking, optional dense embeddings |
| Integrations | Google OAuth, Gmail API, web search |

## Project status

<sub>Active development · MVP</sub>

Astra AI is an evolving project. The public `main` branch does not yet contain every capability described here. Some of the newer work is being developed in [PR #52](https://github.com/mostafa0155130120-dotcom/Astra-AI/pull/52) and [PR #53](https://github.com/mostafa0155130120-dotcom/Astra-AI/pull/53).

Current implementation notes:

- Document ingestion supports PDF, DOCX, TXT, CSV, and XLSX, with chunking and source metadata.
- Lexical retrieval is available; Gemini-based dense embeddings are optional and require provider configuration.
- Tasks and memory are designed to be requested conversationally, rather than managed through separate manual panels.
- Research and webpage access have practical limitations; search results and fetched pages are not a guarantee that every source can be accessed or verified.
- Gmail and Google sign-in require OAuth configuration and end-to-end testing.
- OCR for scanned PDFs, fully interactive browser automation, and production-grade operational hardening are not currently included.

This README describes the project's direction and current implementation work. It does not claim that every capability is deployed or production-ready.

## Project direction

The goal is to make Astra feel less like a toolbox and more like a capable assistant: understand what the user is trying to accomplish, bring the right capabilities together, keep useful context when asked, and communicate the result clearly.

The project is focused on improving:

- Reliable intent detection and specialist coordination.
- More grounded answers with traceable sources.
- Useful document retrieval and context handling.
- Safe, explicit execution of actions that affect user data.
- A consistent, natural conversational experience.
- Maintainable architecture and meaningful automated testing.

## Repository

The codebase is organized into a frontend application and a backend service:

```text
Astra-AI/
├── backend/       # FastAPI application, orchestration, agents, integrations
├── frontend/      # Next.js conversational interface
├── docs/          # Project and engineering documentation
└── .github/       # CI workflows
```

For implementation details, local setup, environment configuration, and development commands, see the [development documentation](docs/) and the example environment file. The interactive API documentation is available at `/docs` when running the backend locally.

## Status and contributions

Astra AI is under active development. Feedback, bug reports, and thoughtful contributions are welcome through [GitHub Issues](https://github.com/mostafa0155130120-dotcom/Astra-AI/issues) and pull requests.

---

<p align="center">
  <strong>Astra AI</strong><br/>
  <sub>A more connected way to work with AI.</sub>
</p>
