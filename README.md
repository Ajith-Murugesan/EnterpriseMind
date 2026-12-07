# EnterpriseMind

AI-powered enterprise knowledge and operations platform built with React, TypeScript, FastAPI,
PostgreSQL, pgvector, Redis, Groq, LangChain, and LangGraph.

## Current implementation

The project foundation includes:

- React 19, TypeScript, Vite, React Router, TanStack Query, Zustand, Axios, and Tailwind CSS.
- The approved responsive EnterpriseMind application shell and initial dashboard.
- FastAPI with versioned APIs, typed settings, request IDs, stable validation errors, and health
  probes.
- Identity persistence, Argon2id password hashing, access tokens, rotating HttpOnly refresh
  sessions, logout revocation, and server-enforced permission dependencies.
- Provider-neutral LLM contracts with deterministic local and Groq adapters, model allowlisting,
  immutable versioned prompts, structured-output validation, and model execution traces.
- Persistent owner-scoped conversations with ordered messages, token-aware context summaries,
  idempotent SSE streaming, cancellation, retry, archive, restore, and retention-aware deletion.
- Governed PDF, DOCX, TXT, and Markdown ingestion with content-based validation, isolated
  extraction, versioned processing attempts, atomic chunk activation, replacement, collection
  access, preview, reprocessing, and content deletion.
- PostgreSQL with pgvector and Redis services through Docker Compose.
- Frontend and backend test scaffolding.

Feature modules are being implemented in the dependency order defined by the product backlog.

Uploaded document binaries are stored under `.data/documents` by default. This location is
ignored by Git and can be changed with `ENTERPRISEMIND_DOCUMENT_STORAGE_ROOT`. Embeddings and
vector retrieval are intentionally introduced by the next knowledge-indexing module.

## Local development

### Backend

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload
```

The API is available at `http://localhost:8000`. OpenAPI documentation is available at
`http://localhost:8000/docs`.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

The application is available at `http://localhost:5173`.

### Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

This starts the frontend, backend, PostgreSQL with pgvector, and Redis.

## Validation

```bash
make backend-test
make frontend-test
make frontend-build
make lint
```

## Product documentation

- [Business Requirements Document](docs/brd.md)
- [Product Delivery Backlog](docs/product-backlog.md)
- [Interactive UI/UX Wireframes](docs/wireframes/index.html)