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
- Provider-neutral LLM contracts with a deterministic local adapter and official LangChain
  `ChatGroq` integration, model allowlisting, immutable versioned LangChain prompts,
  structured-output validation, and model execution traces.
- Persistent owner-scoped conversations with ordered messages, token-aware context summaries,
  idempotent SSE streaming, cancellation, retry, archive, restore, and retention-aware deletion.
- Governed PDF, DOCX, TXT, and Markdown ingestion with content-based validation, isolated
  extraction, versioned processing attempts, atomic chunk activation, replacement, collection
  access, preview, reprocessing, and content deletion.
- Normalized document/query embeddings, migration-managed pgvector and full-text indexes,
  permission-aware semantic and hybrid retrieval, collection/document filters, deterministic
  ranking, and citation-ready enterprise search results.
- Grounded RAG orchestration with bounded untrusted-evidence context, structured answers,
  explicit insufficiency outcomes, validated citations, persisted message evidence, current-access
  source resolution, and a wireframe-aligned grounded chat experience.
- A startup-validated business-tool registry with schema-validated invocation, authorization,
  bounded execution, approval pauses, idempotent writes, redacted audit history, controlled
  order/customer simulations, support tickets, grounded policy search, and immutable email drafts.
- Durable LangGraph workflows with policy-validated supervisor routing, authorized knowledge,
  operations, controlled-research, analysis, and report specialists, versioned checkpoints,
  bounded retries and timeouts, idempotent cancellation/resume, and complaint investigations.
- Immutable human approvals with exact-action payload hashes, expiry, separation of duties,
  optimistic decision versions, write-once audit events, linked tool receipts, and checkpoint-safe
  workflow resume or termination.
- Versioned guardrail policies with protected invariants, prompt-injection detection, sensitive-data
  redaction, unsupported-request handling, safe-output validation, auditable decisions, and curated
  safety evaluations across chat, RAG, tools, and agent entry points.
- Bounded Redis short-term memory with isolated conversation, workflow-state, and tool-result
  namespaces; PostgreSQL-safe fallback; relevance-aware conversation summaries and provenance;
  explicit user preferences; and observable retention cleanup.
- Authorized dashboard and operational analytics for LLM usage, agent reliability, approval waits,
  and privacy-safe RAG quality, with bounded date ranges and CSV export.
- Durable owner-scoped reports generated from completed workflow state, immutable report versions,
  structured quality/evidence metadata, and JSON export without repeating model or tool side effects.
- PostgreSQL with pgvector and Redis services through Docker Compose.
- Frontend and backend test scaffolding.

Feature modules are being implemented in the dependency order defined by the product backlog.

The application-owned LLM provider contract keeps model integration replaceable. Configure
`ENTERPRISEMIND_LLM_PROVIDER=groq`, an approved Groq model in the allowlist/default settings, and
`ENTERPRISEMIND_GROQ_API_KEY` to use GroqCloud through `langchain-groq`; the default `fake`
provider remains deterministic and network-free for local development and automated tests.
Enterprise retrieval remains application-owned so document and collection authorization is
enforced before authorized pgvector results are composed into LangChain prompt templates.
For local embedding inference, set `ENTERPRISEMIND_EMBEDDING_PROVIDER=sentence-transformers` and
select a 384-dimensional model such as `sentence-transformers/all-MiniLM-L6-v2`. Documents
embedded under a previous provider or model must be reprocessed before they appear in searches.
Set `ENTERPRISEMIND_TAVILY_API_KEY` to enable bounded public web search. Tavily runs as a governed,
read-only EnterpriseMind tool: requests pass through permission checks, guardrails, timeout and
tool-call budgets, and immutable execution auditing. Public results are retained as untrusted
cited evidence; they never bypass the authorization-aware enterprise RAG path.

Uploaded document binaries are stored under `.data/documents` by default. This location is
ignored by Git and can be changed with `ENTERPRISEMIND_DOCUMENT_STORAGE_ROOT`. The deterministic
normalized hash provider supports local development and CI without model downloads. Install
`backend[embeddings]` and configure `ENTERPRISEMIND_EMBEDDING_PROVIDER=sentence-transformers` to
use a compatible Sentence Transformers model. Reprocess documents created before migration
`20261207_0005` to generate their vectors.

Grounded answers are available through `POST /api/v1/rag/query` and grounded conversation messages
through `POST /api/v1/chat/conversations/{conversation_id}/messages/grounded`. Answers never expose
persisted source snapshots after access is revoked: source cards and
`GET /api/v1/rag/sources/{message_id}/{evidence_id}` re-check current document authorization.

The versioned deterministic RAG evaluation dataset is in `backend/evaluation/rag_v1.json`. Generate
machine-readable and human-readable reports without a live model provider:

```bash
cd backend
python -m app.evaluation.rag evaluation/rag_v1.json predictions.json \
  --json-output rag-report.json --markdown-output rag-report.md --enforce-thresholds
```

Standard CI uses deterministic metrics and does not call a live provider. The optional
`app.evaluation.judge.judge_answer_with_model` interface records model-judge executions as normal
model traces when deeper evaluation is explicitly requested.

Authorized users can inspect and invoke enabled business tools through `GET /api/v1/tools` and
`POST /api/v1/tools/{tool_name}/execute`. Every known-tool attempt is retained in
`GET /api/v1/tools/executions/history`, including validation failures, policy blocks, timeouts,
cancellations, approval pauses, and successful results. High-priority or policy-matched tickets
pause until a different user with approval permission resumes the execution. Email drafts are
created only from facts found in a completed tool result and can be marked ready for manual
delivery, but the platform does not send them.

Authorized users can start and monitor bounded workflows through
`POST /api/v1/agents/executions`, list them with `GET /api/v1/agents/executions`, inspect the
checkpoint timeline, cancel active work, and resume failed or timed-out runs without repeating
completed side effects. Managers and administrators can monitor all executions; other users see
only their own workflows.

Policy-matched actions create approval requests exposed through `GET /api/v1/approvals`.
Authorized reviewers can inspect the sanitized exact action and immutable event history, then use
`POST /api/v1/approvals/{approval_id}/approve` or `/reject` with the current decision version.
Approvals cannot be self-decided, reused after expiry, or applied when the action payload changes.

Administrators can inspect the active guardrail policy and seven-day decision summary through
`GET /api/v1/guardrails`, create a validated immutable version with `PUT /api/v1/guardrails/policy`,
restore a prior configuration through `/policy/{version}/rollback`, and run the curated safety set
through `POST /api/v1/guardrails/evaluate`. Protected authorization, citation, unsupported-claim,
injection, redaction, and tool-allowlist controls cannot be disabled.

Conversation memory remains scoped to one user and one conversation. Recent context is cached with
bounded TTLs while durable messages, summaries, workflow checkpoints, approvals, and explicit
preferences remain in PostgreSQL. Users can inspect or regenerate summaries through
`GET /api/v1/memory/conversations/{conversation_id}` and `/regenerate`, and manage explicit
preferences through `/api/v1/memory/preferences`. Administrators can inspect the retention matrix
and run dry-run or active cleanup through `/api/v1/memory/retention` and `/api/v1/memory/cleanup`;
approval records are preserved.

Authenticated users receive owner-scoped dashboard metrics through `GET /api/v1/analytics/overview`.
Managers and administrators can inspect bounded operational analytics through `/llm-usage`,
`/agents`, and `/rag`, and export aggregate CSV data through `/api/v1/analytics/export`. Reports can
be generated from an authorized completed workflow with `POST /api/v1/reports`, then listed,
inspected, or exported without rerunning the source workflow.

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