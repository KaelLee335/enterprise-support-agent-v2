# Enterprise Support Agent V2 | Enterprise after-sales support agent

**English** | [简体中文](README.zh-CN.md)

A full-stack Python agent demo for e-commerce after-sales: order lookup, policy Q&A, logistics lookup and human approval organised into an observable, evaluable workflow with tenant boundaries. The project migrates the Dify prototype into code and covers FastAPI, PostgreSQL, pgvector, LangChain, LangGraph, RAG, Langfuse, pytest, Docker Compose and Vue 3.

## Overview

- **Business flow**: identity and tenant check → FastAPI → LangGraph routing → PostgreSQL order/ticket lookup, policy RAG, mock logistics or approval flow.
- **Vue workbench**: Dashboard, support chat, orders, approvals, knowledge base, evaluation and observability pages.
- **RAG and tracing**: Chroma is the default retrieval backend for the existing demo; pgvector provides isolated PostgreSQL vector retrieval and comparison. Policy sources and evidence are displayed, and Langfuse can record requests, graph nodes and model generations.
- **Engineering checks**: role and tenant isolation, approval task assignment, pytest, GitHub Actions and Docker Compose.

**Stack:** Python 3.12 · FastAPI · PostgreSQL 16 · SQLAlchemy 2 · Alembic · pgvector · LangChain · LangGraph · Chroma · Langfuse · SQLite (local demo and checkpoints) · Vue 3 · Vite · Docker Compose

## PostgreSQL and pgvector

PostgreSQL is the main direction for the business data layer: tenants, orders, after-sales records, tickets, approvals and run records use SQLAlchemy 2.x, Alembic and tenant-constrained repositories; pgvector is used for isolated policy-vector experiments and retrieval comparison. The existing Chroma collection remains the default RAG backend for the demo, and LangGraph checkpoints are still managed by SQLiteSaver. Existing data in SQLite/Chroma stays independent and is never overwritten by the experimental index.

Business data models, migrations and verification records: [`PostgreSQL implementation record`](docs/phase1_postgres_foundation.md).

## Business flow and demo

**Vue workbench → FastAPI identity and tenant check → LangGraph → PostgreSQL orders and tickets / Chroma policy RAG / mock logistics / approval interrupt → answer and run record**

| Capability | What the demo shows |
|---|---|
| Support chat | Order lookup, policy Q&A, cited evidence and node execution events |
| Human approval | The request pauses after submission and resumes with the assigned approver |
| E-commerce and logistics | MockShop adapter, fictional after-sales eligibility, mock logistics API and webhook idempotency |
| Workbench and evaluation | Orders, run records, dev set and observed OOS results shown per current identity |
| Observability | Local run records; with Langfuse enabled, requests, graph nodes and model calls |

Locally you can start with "check order 1001" or "how long does a refund take?"; the approval flow uses the `approved_demo` state.

**Local verification snapshot (2026-12-01):** after the targeted RAG grounding fix, the full pytest suite reports **243 passed**; the isolated PostgreSQL migration, seed and backup/restore had passed earlier. RAG regression results and evaluation conventions are in [`Evaluation record`](docs/evaluation_and_observability.md).

**Local verification snapshot (2026-12-05 15:00):** full pytest **428 passed / 50.04s** (29 more than 399). This round fixed the "upper bound" wording: `signed for less than a day` used to parse as `null`, which disabled the whole after-sales eligibility decision, so a customer asking "I received it less than a day ago, can I return it if there is a quality problem?" only got "please provide the order number". The upper bound is now stored separately in `stated_days_upper_bound` (`days_since_received` stays `null`, no invented day count) and is used to **bring the window into range** (`less than N days` ⇒ days ≤ N−1). After rebuilding the image with `docker compose build support-agent` in WSL, five phrasings were checked on the real service: `less than a day` → window open, `less than sixteen days` → still open, `less than thirty days` → undecidable, custom product → no-reason return excluded but the quality channel still open, `signed 12 days ago` → exact day count still takes precedence.

**Local verification snapshot (2026-12-05):** full pytest **399 passed / 50.98s**; all three Phase 2 items (P2.1 idempotent ticket-corpus import, P2.2 `GET /tickets/metrics`, P2.3 `GET /tickets/{id}/runs` four-state check) are complete. Three containers healthy, `8000` `/health` returns `{"status":"ok"}`, the sha1 of `agent/eligibility.py` and `agent/nodes.py` inside the image matches the local workspace (no stale image), and CI on `9003239` is green. Phase 3 still needs two entry conditions: the identity source and who may create tenants.

## Architecture

```mermaid
flowchart LR
  U[Vue 3 workbench] -->|Bearer demo token + JSON| V[Vite /api proxy]
  V --> F[FastAPI API]
  F --> A[Bearer principal → tenant membership / role / customer]
  A --> G[LangGraph routing and state flow]
  G -->|order/ticket lookup| S[(PostgreSQL business data)]
  G -->|policy Q&A| R[LangChain RAG]
  R --> C[(Chroma default policy vector store)]
  R -. isolated experiment .-> PGV[(PostgreSQL + pgvector)]
  R --> M[SiliconFlow embedding / Qwen]
  G -->|refund request| H[SQLite checkpoint / demo approval]
  H --> T[(PostgreSQL assigned approval tasks)]
  A -->|customer owner / service grant / admin scope| S
  G -->|logistics lookup| L[Local mock logistics HTTP API]
  G -->|e-commerce order / after-sales eligibility| I[MockShop adapter]
  I -->|HTTP| P[Local MockShop API]
  F -->|signed webhook| W[SQLite event inbox]
  G --> F --> V --> U
```

Vue calls the backend through the local FastAPI app; model keys live in the backend `.env`. Customers query their own orders, service agents need a customer grant, approvers handle assigned tasks, and admin scope is bounded by the tenant. Refund approval is recorded as `approved_demo`.

## Running locally

```powershell
python -m pip install uv==0.11.11
uv sync --locked --extra dev
uv run --locked uvicorn support_agent.main:app --reload --app-dir src
```

When running the API directly on the host, start the mock logistics service (8091) and the MockShop API (8092) in two more terminals: `uv run --locked uvicorn support_agent.mock_logistics:app --host 127.0.0.1 --port 8091 --app-dir src` and `uv run --locked uvicorn support_agent.mock_shop_api:app --host 127.0.0.1 --port 8092 --app-dir src`. Docker Compose starts both mocks and wires them to the agent automatically.

If the default pip mirror is unreachable, switch to a reachable one:

```powershell
python -m pip install -i https://mirrors.aliyun.com/pypi/simple uv==0.11.11
uv sync --locked --extra dev --default-index https://mirrors.aliyun.com/pypi/simple
```

Open <http://127.0.0.1:8000/docs>. Health is `GET /health` (no auth); order lookup is `GET /orders/{order_id}`; agent chat is `POST /chat`, and the approval and run-record endpoints all require a Bearer demo identity. V1-imported orders use `legacy-demo`; the fixed case `1001` uses `demo-a`.

### Local demo identities

Fixed demo tokens reproduce roles and tenant boundaries:

- `demo-a-local-token` → `user-demo-a` → `demo-a`
- `demo-a-approver-local-token` → `user-demo-a-approver` → `demo-a` → demo approver
- `demo-a-approver-alt-local-token` → alternate demo approver in the same tenant
- `demo-a-service-local-token` → support agent in the same tenant; only the customer scope granted by an admin
- `demo-a-admin-local-token` → tenant admin; can manage this tenant's user roles, service grants and approval assignment, but cannot read all orders because of it
- `demo-b-local-token` → `user-demo-b` → `demo-b` → store B requester
- `legacy-demo-local-token` → `user-legacy-demo` → `legacy-demo`

Requests use `Authorization: Bearer demo-a-local-token`. The token maps to a principal; the server reads role and customer bindings from SQLite tenant-membership records, and permissions are enforced by both database queries and the API.

SQLite checkpoints are written to `data/checkpoints.sqlite` by default; the local SQLite business sample database is `data/support_agent.db`.

### Vue demo frontend

With the backend running, in a new terminal:

```powershell
cd frontend
npm install --legacy-peer-deps
npm run dev
```

Open <http://127.0.0.1:5173>. Vite proxies `/api` to the local FastAPI app. The workbench includes Dashboard, support chat, orders, approvals, RAG knowledge base, evaluation centre and observability pages. Details: [`docs/vue_frontend.md`](docs/vue_frontend.md) and [`Enterprise workbench / Langfuse guide`](docs/enterprise_workbench_guide.md).

## Demo walkthrough

1. Confirm <http://127.0.0.1:8000/health> returns `{"status":"ok"}`, start the Vue frontend and open <http://127.0.0.1:5173>.
2. In support chat, enter "check order 1001" and inspect the order status and permission scope.
3. Enter "how long does a refund take?" and inspect the policy answer, source ids and retrieval evidence.
4. Enter "check logistics for order 1001" and inspect the trail returned by the local mock logistics service.
5. Enter "request a refund for order 1001", then switch to the approver and process the pending task.
6. In the after-sales demo panel, check eligibility for order `2003` or `2006` and create a mock request.

A 5-minute talk track is in [`Demo talk track`](docs/demo_talk_track.md). Full startup steps are in [`Demo runbook`](docs/demo_runbook.md). Policy Q&A calls the configured model service.

API and evaluation conventions: [`API reference`](docs/api_reference_v2_1.md), [`Evaluation record`](docs/evaluation_v2_1.md), [`Architecture diagram`](ARCHITECTURE.md).

## Tests

```powershell
uv run --locked pytest
```

## Policy retrieval (Phase 2)

Copy `.env.example` to `.env` and set `SILICONFLOW_API_KEY`. For Docker Compose, also set `PROJECT_DATA_DIR` to the host data directory, for example `./data`. Then run in the project virtual environment:

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# edit .env and fill in SILICONFLOW_API_KEY
\.venv\Scripts\Activate.ps1
python scripts/index_policies.py
python scripts/search_policies.py "What if a custom product has a quality problem?"
python scripts/ask_policy.py "What if a custom product has a quality problem?"
```

Each short policy file becomes one retrieval chunk; the vector index lives in `data/vector_store/`. `ask_policy.py` and `POST /chat` pass retrieved evidence to the configured chat model and check that the citations in the answer come from this retrieval.

## Human approval (Phase 4)

Refund requests pause and are stored in `data/checkpoints.sqlite`, while an approval task is created with tenant, requester, actor and approver. Only the assigned approver can view and decide; self-approval by the requester is rejected before the task is created. A decision updates the `approved_demo` state.

### Local mock logistics API

Compose starts three services: `mock-logistics`, `mock-shop` and the agent. After checking tenant/store/customer scope, the agent calls MockShop through the adapter; the logistics service uses a service key and returns a JSON trail. Configuration is in `.env.example`.

## Evaluation and tracing (Phase 5)

Run `python scripts/evaluate_agent_routes.py` to evaluate labelled routing, order arguments and tool results against a temporary database; run `python scripts/evaluate_agent_safety.py` to check write-operation boundaries; `pytest` runs fault injection and API regressions. RAG evaluation uses `python scripts/evaluate_retrieval.py` and needs a local SiliconFlow key. Evaluation conventions, known bad cases and trace fields: [`docs/evaluation_and_observability.md`](docs/evaluation_and_observability.md). Every API response carries `X-Trace-ID`; logs are JSON on stdout.

RAG evaluation reports, answer samples and bad-case records: [`Evaluation record`](docs/evaluation_and_observability.md) and [`Answer review`](docs/rag_answer_manual_review.md).

## End-to-end demo

See [`Demo runbook`](docs/demo_runbook.md) for the full startup and walkthrough steps.

## Architecture and API

System structure: [`Architecture diagram`](ARCHITECTURE.md); API contract: [`API reference`](docs/api_reference_v2_1.md); full run steps: [`Demo runbook`](docs/demo_runbook.md). Learning material and fault records: [`Learning index`](docs/learning/README.md) and [`Fault cases`](docs/troubleshooting/fault_cases.md).

Besides `answer`, `POST /chat` returns two checkable decision structures: `aftersale_assessment` (source of the days-since-delivery, the 7-day and 15-day windows, whether proof and human review are required) and `safety` (whether clarification is required and which facts are missing, whether the request is authorised, whether personal data was actually disclosed). Both are computed by pure functions; field semantics and the `null ≠ false` convention are in [`API reference`](docs/api_reference_v2_1.md#chat-响应里的可核对判定).

Ticket operations metrics are at `GET /tickets/metrics`: status distribution, open duration and first-response duration, over exactly the same scope as the ticket queue. Unanswered tickets are counted but excluded from the first-response mean, and `null` means the group has no samples; see [`API reference`](docs/api_reference_v2_1.md#ticketsmetrics-的口径p22). The four cards at the top of the workbench "after-sales tickets" page read this endpoint.

The `run_id` in ticket messages is resolved by `GET /tickets/{ticket_id}/runs`: four states `linked` / `foreign_run` / `missing_run` / `unlinked`, plus three independent booleans `checked` / `resolvable` / `openable`. **`checked=false` means there is no id to check, not that the check passed** — imported corpus tickets are exactly this case, and reading only `resolvable` would look like a pass. Semantics: [`API reference`](docs/api_reference_v2_1.md#ticketsticket_idruns-的判定p23).

## Docker Compose

Works on Linux, macOS and Windows with Docker Engine or Docker Desktop plus the Compose plugin. Before the first run, prepare the backend `.env` and the host data directory in the repository root.

Linux/macOS:

```bash
cp .env.example .env
mkdir -p data
```

Set `PROJECT_DATA_DIR=./data` and `SILICONFLOW_API_KEY` in `.env`. Windows PowerShell:

```powershell
Copy-Item .env.example .env
New-Item -ItemType Directory -Force data
```

On Windows Docker Desktop, `PROJECT_DATA_DIR` may be an absolute path such as `D:/projects/enterprise-support-agent-v2/data`; make sure Docker Desktop is allowed to access that drive. On every platform the target data directory must already exist, because Compose uses explicit bind mounts.

Before the first start, build the policy vector index with the host Python environment:

```bash
uv sync --locked --extra dev
uv run python scripts/index_policies.py
```

Then build and start the three containers:

```bash
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

Once `support-agent` is healthy, open <http://localhost:8000/health> and <http://localhost:8000/docs>. If port 8000 is taken, change the left-hand host port in `compose.yaml` to a free one, for example `8001:8000`, and use that address. To follow logs or stop:

```bash
docker compose logs -f support-agent
docker compose down
```

The database, checkpoints and Chroma index live in the host directory given by `PROJECT_DATA_DIR` and survive container rebuilds and `docker compose down`. Deleting that directory deletes the local run data. The Dockerfile installs locked dependencies and source in separate layers, so source changes reuse the dependency cache.

### WSL environment

The current Windows + WSL deployment builds from the WSL filesystem directory `/opt/project2` and mounts persistent data at `/mnt/d/project_2/data`. Set `PROJECT_DATA_DIR=/mnt/d/project_2/data` in `.env` and run Compose from `/opt/project2`. That build directory avoids a BuildKit permission problem seen on `/mnt/d` on this machine; other Docker environments need neither WSL nor `/opt/project2`. WSL-specific acceptance scripts: `scripts/verify_phase6.sh`, `scripts/verify_v21.sh` and `scripts/update_wsl_and_verify.sh`.

## Migration notes

V1 asset provenance, field differences and the RET-01/QUA-01 comparison: [`docs/migration.md`](docs/migration.md). New rules are maintained separately as explicit V2 rules and never modify the original V1 rules.

## Enterprise workbench and Langfuse

The Vue workbench now includes Dashboard, support chat, orders, human approval, RAG knowledge base, evaluation centre and local observability. The dashboard, order and approval lists come from FastAPI and SQLite queries guarded by identity/tenant scope; the chat timeline is produced by real LangGraph node wrappers. Node events are returned with the response; token streaming is not supported yet.

Langfuse uses Python SDK v5 and the LangChain CallbackHandler and is off by default. To enable it, set `LANGFUSE_ENABLED=true`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL` in the backend `.env`; the keys are read only by the backend. Cloud Trace has been verified with synthetic policy questions, covering the request, graph nodes and `ChatOpenAI` generations.

The evaluation page reads the in-repo dev set, reports and OOS regression files; the datasets are shown separately. Evaluation conventions, observability fields and workbench structure: [`Evaluation and observability notes`](docs/evaluation_and_observability.md) and [`Workbench guide`](docs/enterprise_workbench_guide.md).
