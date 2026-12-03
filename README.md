# ARTH Project Management Platform

A lightweight, Jira/Trello-inspired project management app: users register, create projects, add members, and manage tasks. All access decisions go through one **centralized, configurable Policy-Based Access Control (PBAC)** layer — there is no RBAC.

**Stack:** FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL · Redis · WebSockets · React 18 (Vite) · Docker Compose · GitHub Actions

**Includes the assignment's bonus items:** configurable PBAC, refresh tokens, activity timeline, audit log, email notifications, Redis caching, background jobs, WebSocket live updates, drag-and-drop Kanban board, integration tests and CI/CD, file attachments and a paginated audit-log view — see [Bonus features](#bonus-features).

## Contents

1. [Project overview](#project-overview) · 2. [Architecture overview](#architecture-overview) · 3. [Technology choices](#technology-choices) · 4. [Setup instructions](#local-development-no-docker) · 5. [Docker instructions](#docker-instructions) · 6. [Environment variables](#environment-variables) · 7. [API documentation](#api-documentation) · 8. [Assumptions](#definitions--assumptions) · 9. [Trade-offs](#trade-offs) · [Flowcharts](#flowcharts) · [Tests](#tests) · [CI/CD](#cicd)

---

## Project overview

**What it does:** users register and log in, create projects, add other users as members, and create, assign, search, filter and move tasks through `Pending → In Progress → Completed`. A dashboard summarizes each user's work.

**Core rules**
* Only members can see a project; only the owner can edit/delete it or manage members.
* A task can be completed only when it has an assignee and both title and description are filled in.
* Authorization is **Policy-Based (PBAC)**, never role-based: every decision is `authorize(user, action, resource)` against JSON policies, deny by default.

**Deliverables:** FastAPI REST API, React client, PostgreSQL schema with migrations, Docker Compose, tests, GitHub Actions CI, Postman collection and OpenAPI export.

## Technology choices

| Area | Choice | Why |
|---|---|---|
| API | **FastAPI** (Python 3.12) | Type-driven validation, automatic OpenAPI/Swagger, async WebSocket support |
| ORM / migrations | **SQLAlchemy 2 + Alembic** | Mature, explicit models; versioned, reversible schema changes |
| Database | **PostgreSQL 16** | Relational integrity for users/projects/tasks; SQLite is used only for fast tests |
| Validation / config | **Pydantic v2 / pydantic-settings** | One source of truth for request schemas and environment config |
| Auth | **JWT access tokens + rotating refresh tokens, bcrypt** | Stateless requests, server-side revocation, safe password storage |
| Authorization | **Custom JSON-policy PBAC engine** | Configurable and testable without running another service |
| Cache / realtime | **Redis, WebSockets** | Fast dashboard stats; live task updates without polling |
| Frontend | **React 18 + Vite**, React Router, Axios | Fast dev/build, simple component model |
| Containers / CI | **Docker Compose, nginx, GitHub Actions** | One-command run; automated tests and image builds |
| Testing | **pytest, vitest, Playwright (manual e2e)** | Unit, API and integration coverage on both stacks |

---

## Quick start (Docker)

```bash
docker compose up --build
```

| Service | URL |
|---|---|
| Web app | http://localhost:3000 |
| API + Swagger UI | http://localhost:8000/docs (ReDoc: `/redoc`) |
| Mail catcher (Mailpit) | http://localhost:8025 — every notification email lands here |

Migrations run automatically when the backend container starts. Optional demo data:

```bash
docker compose exec backend python -m app.seed
# logins: alice@example.com / bob@example.com / carol@example.com — password: Passw0rd1
```

## Docker instructions

Prerequisite: Docker Desktop running. From the project root:

| Task | Command |
|---|---|
| Build and start everything | `docker compose up --build` |
| Start in the background | `docker compose up -d --build` |
| Load demo users and data | `docker compose exec backend python -m app.seed` |
| View logs | `docker compose logs -f backend` |
| Stop (keep data) | `docker compose down` |
| Stop and **delete** database + uploads | `docker compose down -v` |
| Open a database shell | `docker compose exec db psql -U arth -d arth_pm` |

Services: `db` (PostgreSQL), `redis`, `mailpit` (mail catcher), `backend` (FastAPI, runs migrations on start), `frontend` (nginx serving the build and proxying `/api`, including WebSockets). Data lives in the named volumes `pgdata` and `uploads`. Change the secret for any shared deployment: copy the root `.env.example` to `.env` and set `SECRET_KEY`.

### Viewing emails (Mailpit)

Mailpit is a local mail catcher: the app sends real SMTP mail to it, and nothing leaves your machine.

1. Open http://localhost:8025 (the Mailpit inbox).
2. In the app (http://localhost:3000), log in as `alice@example.com` (after seeding, password `Passw0rd1`).
3. Trigger an email:
   * **Add bob to a project** (project page → Members) → bob receives "added to project".
   * **Assign a task to bob** (create or edit a task) → bob receives "task assigned". Assigning to yourself sends nothing.
   * **Set a due date within 24 hours** on an assigned, not-completed task → a deadline reminder is sent on the next scheduler run (every 15 min; `REMINDER_INTERVAL_SECONDS` to change).
4. Refresh Mailpit; the message appears within a second or two.

## Local development (no Docker)

```bash
# 1. Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # point DATABASE_URL at your Postgres (or sqlite:///./dev.db)
alembic upgrade head
uvicorn app.main:app --reload   # http://localhost:8000/docs

# 2. Frontend (new terminal) — /api is proxied to :8000 by Vite
cd frontend
npm install
npm run dev                     # http://localhost:5173
```

## Tests

```bash
cd backend
python -m pytest -q                       # 151 tests (+1 real-Redis test, see below), SQLite in-memory
python -m pytest -q -m unit               # 37 unit tests  - pure logic, no DB/HTTP
python -m pytest -q -m api                # 91 API tests   - endpoints through the FastAPI test client (incl. WebSockets)
python -m pytest -q -m integration        # integration    - full workflow, token lifecycle, real Alembic migrations, real Redis
TEST_DATABASE_URL=postgresql+psycopg2://user:pw@localhost/arth_test python -m pytest -q   # same suite on PostgreSQL
REDIS_TEST_URL=redis://localhost:6379/15 python -m pytest -q -m integration              # adds the real-Redis test
cd ../frontend && npm test                # 11 frontend unit tests (validators, board logic, WebSocket URL/backoff)
```

* **Unit** (`test_unit.py`): hashing, JWT tampering, refresh-token hashing, every policy predicate, the full PBAC allow/deny matrix, schema validation, email/cache/background fallbacks.
* **API** (`test_auth`, `test_projects_tasks`, `test_pbac`, `test_refresh_tokens`, `test_activity`, `test_notifications`, `test_cache`, `test_websocket`): status codes, validation, envelope, search/filter/pagination, data-leak checks, token rotation and reuse detection, timeline, emails, cache invalidation, authenticated live WebSocket delivery.
* **Integration** (`test_integration.py`, `test_redis_real.py`): register → invite → assign → progress → complete → remove member → delete; migrations applied/checked/reverted; cache against a real Redis.
* Also exercised end-to-end against real PostgreSQL, Redis, an SMTP server and WebSocket clients, and the UI in headless Chrome (drag-and-drop, live updates between two users, silent token refresh).
* **Manual API testing:** import `docs/ARTH.postman_collection.json` into Postman (set `baseUrl`, run Register → Login; tokens and ids are saved automatically), or use Swagger at `/docs`.

CI runs the suite against both SQLite and PostgreSQL (plus a Redis service), checks migrations match the models (`alembic check`), builds the frontend and the Docker images.

---

## Architecture overview

```
React SPA ──HTTP/JSON──▶ routers ──▶ services ──▶ SQLAlchemy models ──▶ PostgreSQL
 (axios)                    │            │
   ▲                        │            ├──────▶ authorization.authorize(user, action, resource)
   │ WebSocket              │            │              ▲ policies.json + predicates
   │ (live events)          └─ JWT auth  └─ after commit ─┬▶ activity_events (timeline/audit)
   └──────────────── realtime manager ◀─────────────────┼▶ Redis (dashboard cache, invalidated)
                                                         └▶ background jobs ─▶ SMTP / Mailpit
                                        scheduler (asyncio) ─▶ deadline reminders
```

```
backend/app/
├── core/           config (env), security (bcrypt, JWT, refresh tokens), exceptions, logging,
│                   cache (Redis), email, background (job runner), scheduler, realtime (WebSockets)
├── database/       engine/session, declarative base
├── models/         User, Project, ProjectMember, Task, RevokedToken, RefreshToken, ActivityEvent
├── schemas/        Pydantic request/response models (validation)
├── routers/        thin HTTP layer — parse input, call a service, wrap the response
├── services/       business logic (no HTTP, no inline permission checks)
├── authorization/  policy_engine.py · policies.json · project_/task_policies.py · scopes.py
└── tests/
frontend/src/       pages · components · layouts · services (axios) · context (auth, toasts) · hooks · utils
```

**Separation of concerns:** routers never contain rules; services call `authorize(user, action, resource)` and otherwise only deal with data; the authorization package is the only place that knows *who may do what*.

### Database schema

```
users 1──N projects (owner_id, RESTRICT)
users N──M projects via project_members (unique project_id+user_id, CASCADE)
projects 1──N tasks (CASCADE)
users 1──N tasks.created_by (RESTRICT) · users 1──N tasks.assignee_id (SET NULL)
revoked_tokens (jti, expires_at)         — server-side logout denylist
refresh_tokens (user_id CASCADE, token_hash, family_id, expires_at, revoked_at)
activity_events (project_id CASCADE|NULL, actor_id SET NULL, action, entity, message, details JSON)
tasks.reminder_sent_at                    — makes deadline reminders idempotent
```

* `status` / `priority` are strings guarded by `CHECK` constraints (avoids Postgres enum-migration pain).
* Indexes: `users.email` (unique), `projects.owner_id`, `project_members.project_id/user_id`, `tasks.project_id/status/priority/assignee_id` — only columns used in filters/joins.
* The owner automatically gets a `project_members` row, so "visible projects = my memberships" is a single rule.
* Schema is managed exclusively by Alembic (`backend/alembic/versions`); the app never calls `create_all`.

---

## Flowcharts

GitHub renders these diagrams automatically.

### 1. System overview

```mermaid
flowchart LR
    U[User browser<br/>React SPA] -->|HTTP /api| N[nginx]
    U -->|WebSocket /api/ws| N
    N --> API[FastAPI backend]
    API --> PBAC{PBAC<br/>authorize}
    PBAC -->|allowed| SVC[Services]
    PBAC -->|denied| E403[403 error envelope]
    SVC --> DB[(PostgreSQL)]
    SVC --> FS[(Uploads volume)]
    SVC -->|after commit| R[(Redis cache)]
    SVC -->|after commit| WS[WebSocket rooms]
    SVC -->|background thread| M[SMTP / Mailpit]
    WS --> U
```

### 2. Login and silent token refresh

```mermaid
flowchart TD
    A[POST /auth/login] --> B{Credentials valid?}
    B -- no --> B1[401 Invalid credentials]
    B -- yes --> C[Return access token 30 min<br/>+ refresh token 7 days]
    C --> D[Client calls API with access token]
    D --> E{Token valid and not revoked?}
    E -- yes --> F[Request handled]
    E -- expired --> G[POST /auth/refresh]
    G --> H{Refresh token unused and valid?}
    H -- yes --> I[Rotate: revoke old, issue new pair] --> D
    H -- already used --> J[Revoke whole token family] --> K[Back to login]
    H -- invalid or expired --> K
    F --> L[POST /auth/logout]
    L --> M[Revoke access token jti<br/>+ refresh family]
```

### 3. Authorization decision (PBAC)

```mermaid
flowchart TD
    R[Request: user, action, resource] --> P[Find policy rules for the action in policies.json]
    P --> Q{Any rule found?}
    Q -- no --> DENY[Deny by default: 403]
    Q -- yes --> C{All conditions of a rule true?<br/>e.g. is_project_member, is_project_owner,<br/>is_attachment_uploader}
    C -- no --> DENY
    C -- yes --> T{Task being completed?}
    T -- yes --> V{Assignee set and<br/>title + description filled?}
    V -- no --> UN[422 Completion rule not met]
    V -- yes --> OK[Allow]
    T -- no --> OK
```

### 4. Task status workflow

```mermaid
flowchart LR
    P[Pending] -->|start work| I[In Progress]
    I -->|needs assignee, title, description| C[Completed]
    P -->|needs assignee, title, description| C
    I -->|move back| P
    C -->|reopen| I
```

### 5. What happens when a task changes

```mermaid
flowchart TD
    A[PATCH /tasks/id] --> B[authorize task.update]
    B --> C[Save change + activity event<br/>in ONE database transaction]
    C --> D[Commit]
    D --> E[Invalidate dashboard cache of every member]
    D --> F[Publish WebSocket event to the project room]
    D --> G{Assignee changed?}
    G -- yes --> H[Send email in background]
    F --> I[Other users' boards refresh live]
```

### 6. File attachment upload

```mermaid
flowchart TD
    A[POST /tasks/id/attachments] --> B[authorize attachment.upload<br/>project members only]
    B --> C{Extension allowed?}
    C -- no --> X1[422]
    C -- yes --> D[Stream to disk under a random name]
    D --> E{Within size limit?}
    E -- no --> X2[Delete partial file, 413]
    E -- yes --> F[Save metadata + activity event]
    F --> G[Live update to project members]
```

### 7. CI/CD pipeline

```mermaid
flowchart LR
    PUSH[Push to main / pull request] --> BE[Backend job]
    PUSH --> FE[Frontend job]
    BE --> B1[Install deps] --> B2[pytest on SQLite] --> B3[pytest on PostgreSQL + Redis] --> B4[Alembic upgrade + check]
    FE --> F1[npm ci] --> F2[npm test] --> F3[npm run build]
    B4 --> D[Docker job]
    F3 --> D
    D --> D1[docker compose build] --> OK[Green build]
```

---

## Policy-Based Access Control

Single entry point, as specified:

```python
authorize(user, action, resource)   # raises PolicyDenied (403, or the policy's own status) on deny
```

Rules are **data** in [`backend/app/authorization/policies.json`](backend/app/authorization/policies.json) (the *configurable PBAC* bonus); named predicates (`is_project_owner`, `is_task_assignee`, `task_status_in`, …) are code. An action is allowed if **any** rule matches; a rule matches if **all** its conditions hold; anything not allowed — including unknown actions — is **denied**. A typo'd condition name fails at startup, not at request time.

| Action | Rule |
|---|---|
| `project.view` | caller is a project member |
| `project.update` / `project.delete` | caller is the project owner |
| `project.manage_members` | caller is the project owner *(design decision, see below)* |
| `task.create` | caller is a project member |
| `task.view` | caller is a member of the task's project |
| `task.update` | caller **created** the task **or** is its **assignee** |
| `task.delete` | task status is `Todo` **and** caller is the project owner |
| `task.complete` | task has an assignee **and** title + description are filled in |

Notes:

* **Completion is judged on the resulting state.** `PATCH {status: Completed, assignee_id: null}` is rejected, and editing a Completed task so it loses its description is rejected — the policy sees a `TaskView` of what *would* be saved. Completion failures return **422** with a clear message (a business-rule failure); other denials return **403**.
* **Collection endpoints** (list projects, search tasks, dashboard) can't call `authorize()` per row without N+1 queries, so they filter in SQL via `authorization/scopes.py` — the same "membership" rule, kept next to the policies and covered by leak tests.
* The API also returns `permissions` flags (`can_update`, `can_delete`, …) computed by the engine, so the UI hides buttons without re-implementing rules. The backend remains the source of truth.

---

## Bonus features

Every optional item from the assignment is implemented. Mandatory authorization is untouched: all new endpoints reuse the same `authorize()` policies.

| Bonus | How it works |
|---|---|
| **Configurable PBAC** | Rules live in `policies.json`; see above. |
| **Refresh tokens** | Login returns a short-lived access token (30 min) and an opaque refresh token (7 days). Only the SHA-256 hash is stored. `POST /api/auth/refresh` **rotates** it: the old token is revoked and a new one issued in the same *family*. Presenting an already-used token signals theft, so the **whole family is revoked** and the user must log in again. Logout revokes the access token (jti denylist) and the refresh family. The SPA refreshes silently on a `401` (one shared in-flight request) and retries the call. |
| **Activity timeline** | `GET /api/projects/{id}/activity` (members only, newest first, paginated), shown beside the task list. Recorded: project created/updated, member added/removed, task created/assigned/unassigned/status changed/updated/deleted. Events are written in the **same transaction** as the change. No-op saves create no events. |
| **Audit logging** | The same append-only `activity_events` table also records account events (`user.registered`, `user.login`, `user.logout`) with the actor and a timestamp. Policy *denials* are written to the application log, not the table. |
| **File attachments** | `POST/GET /api/tasks/{id}/attachments`, `GET /api/attachments/{id}/download`, `DELETE /api/attachments/{id}`. Project members can view and upload; only the uploader or project owner can delete (PBAC `attachment.*`). Files are stored under a random name (the original is kept only as display metadata and sanitized), checked against an extension allowlist, size-capped while streaming (413 if too big), and removed from disk when the attachment, task or project is deleted. Config: `UPLOAD_DIR`, `MAX_UPLOAD_MB` (default 5), `ALLOWED_UPLOAD_EXTENSIONS`. Docker compose keeps them in the `uploads` volume. Downloads are served as attachments, never rendered inline. |
| **Audit log paging** | `GET /api/auth/audit?page=&limit=&action=` returns the caller's own audit events, newest first, paginated and filterable; shown on the **My Activity** page. |
| **Email notifications** | Sent when you are **added to a project**, when a task is **assigned to you** (create or reassign; never for self-assignment) and when a task's **deadline is approaching** (due within 24 h, not completed, assigned). Delivery is by SMTP; docker compose runs **Mailpit**, so open http://localhost:8025 to read them. `EMAIL_BACKEND=console` just logs them. |
| **Background jobs** | Emails are sent off the request path on a small thread pool, so a slow or failing mail server never delays or fails an API call. A scheduler (asyncio task started at app startup) scans for approaching deadlines every 15 min. Each task is **claimed with an atomic `UPDATE … WHERE reminder_sent_at IS NULL`**, so reminders are never duplicated, even with overlapping runs or several instances; changing a due date re-arms the reminder. |
| **Redis caching** | Dashboard statistics are cached per user (`dashboard:stats:{user_id}`, 60 s TTL). Any change in a project invalidates the cache of **every member** (including a just-removed one). If `REDIS_URL` is empty or Redis is down the app transparently falls back to the database. |
| **WebSockets** | `ws://host/api/ws?token=<access token>`. Authenticated with the same JWT (revoked tokens are rejected), subscribed only to projects the user belongs to; explicit `subscribe` requests go through the `project.view` policy. New members join live, **removed members are cut off immediately**, deleted projects are announced. The UI refreshes the project page, board, timeline, task page and dashboard in place, shows a "Live" indicator and a toast for other people's changes, and reconnects with backoff (then re-syncs). |
| **Drag-and-drop** | Project page → **Board** view: drag cards between *Todo / In Progress / Completed*. The move is optimistic and then confirmed by the API; if the backend refuses (not creator/assignee, or completion rules) the card snaps back and the reason is shown. Cards you cannot update are not draggable; every card also has a status dropdown for keyboard and touch users. |
| **Integration tests, CI/CD** | See Tests and `.github/workflows/ci.yml`. |

**Limits worth knowing:** WebSocket connections live in one process (the Docker image runs one worker); scaling out needs Redis pub/sub fan-out. The background runner is in-process (no retries or persistence across restarts) — Celery/RQ/arq are the next step and the call sites would not change. The board loads up to 100 tasks per project.

---

## API documentation

Interactive docs at `/docs`; a static export is committed at [`docs/openapi.json`](docs/openapi.json) (import into Postman via *Import → File*).

Every response uses one envelope: `{ "success": true, "message": "...", "data": ... }` or `{ "success": false, "message": "...", "errors": [{field, message}] | null }`.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/register` · `/login` · `/logout` | Register, log in (returns access + refresh token), log out (revokes both) |
| POST | `/api/auth/refresh` | Exchange a refresh token for a new pair (rotation + reuse detection) |
| GET | `/api/auth/me` | Current user |
| GET | `/api/auth/audit` | My audit log: `page`, `limit`, `action` (paginated) |
| GET/POST | `/api/projects` | List my projects / create (creator becomes owner + member) |
| GET/PUT/DELETE | `/api/projects/{id}` | View / update / delete |
| GET/POST | `/api/projects/{id}/members` | List / add (by `user_id` or `email`) |
| DELETE | `/api/projects/{id}/members/{user_id}` | Remove member |
| GET/POST | `/api/projects/{id}/tasks` | List (filterable) / create task |
| GET | `/api/projects/{id}/activity` | Project activity timeline (members only, paginated) |
| WS | `/api/ws?token=<access_token>` | Live events for the caller's projects (see Bonus features) |
| GET/POST | `/api/tasks/{id}/attachments` | List / upload a file (multipart `file`) |
| GET | `/api/attachments/{id}/download` | Download an attachment |
| DELETE | `/api/attachments/{id}` | Delete an attachment (uploader or project owner) |
| GET | `/api/tasks` | Search all my tasks: `search`, `status`, `priority`, `project_id`, `assigned_to_me`, `page`, `limit` |
| GET/PUT/PATCH/DELETE | `/api/tasks/{id}` | View / replace / partial update / delete |
| GET | `/api/dashboard/stats` | Dashboard statistics |

Status codes: `200/201`, `401` (missing/invalid/expired/revoked token), `403` (policy denied), `404`, `409` (duplicate email/member, removing owner), `422` (validation, completion rule), `500` (generic message; details only in logs).

Pagination response: `{items, page, limit, total, total_pages}`; `limit` is 1–100. Search is case-insensitive over title + description, with `%`/`_` escaped so they match literally.

---

## Environment variables

Backend (`backend/.env.example`):

| Variable | Purpose | Default |
|---|---|---|
| `DATABASE_URL` | SQLAlchemy URL | `sqlite:///./dev.db` |
| `SECRET_KEY` | JWT signing key (**required & non-default when `ENVIRONMENT=production`**) | dev placeholder |
| `JWT_ALGORITHM` | | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | access-token lifetime | `30` |
| `REFRESH_TOKEN_EXPIRE_DAYS` | refresh-token lifetime | `7` |
| `REDIS_URL` | enables the dashboard cache (empty = off) | empty |
| `DASHBOARD_CACHE_TTL_SECONDS` | cache safety-net TTL | `60` |
| `EMAIL_BACKEND` | `console` / `smtp` / `memory` | `console` |
| `EMAIL_FROM`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_STARTTLS` | SMTP delivery | localhost:1025 |
| `APP_URL` | base URL used in email links | `http://localhost:3000` |
| `ENABLE_SCHEDULER`, `REMINDER_INTERVAL_SECONDS`, `REMINDER_WINDOW_HOURS` | deadline-reminder job | `true`, `900`, `24` |
| `UPLOAD_DIR`, `MAX_UPLOAD_MB`, `ALLOWED_UPLOAD_EXTENSIONS` | attachment storage, size limit, extension allowlist | `uploads`, `5`, common docs/images |
| `ENVIRONMENT` | `development` / `production` | `development` |
| `CORS_ALLOWED_ORIGINS` | comma-separated | localhost:5173,3000 |
| `LOG_LEVEL`, `BCRYPT_ROUNDS`, `POLICY_FILE` | logging, hash cost, custom policy file | `INFO`, `12`, built-in |

Frontend (`frontend/.env.example`): `VITE_API_BASE_URL` (default `/api`; public value only). Compose-level variables are in the root `.env.example`.

---

## Definitions & assumptions

* **Active project** = a project you can see with at least one task that is not Completed. **Pending task** = any task that is not Completed.
* **Required fields for completion** = non-blank `title` and `description` (plus an assignee). Configurable in `policies.json` (`task_required_fields_filled`).
* **Who manages members?** The spec doesn't say; only the **owner** may add/remove members. The owner cannot be removed.
* **Assignees must be project members** (validated on create/update → 422).
* **Removing a member** unassigns their tasks in that project (reported in the response) so no task points at a non-member.
* **Deleting a project** cascades to its memberships and tasks. A user who owns projects can't be hard-deleted (`RESTRICT`); there is no user-deletion API.
* **Non-members get 403** (not 404) for existing projects — clearer for API consumers, at the cost of confirming a project ID exists. Switch to 404 if enumeration matters.
* **Update vs. owner:** per spec, the project owner can *not* update a task they neither created nor are assigned to; they can still delete it while it is `Todo`.
* Passwords: ≥ 8 chars with a letter and a digit, ≤ 72 bytes (bcrypt limit).

## Trade-offs

* **Logout:** JWTs are stateless, so logout stores the access token's `jti` in `revoked_tokens` and revokes the refresh-token family. Cost: one extra indexed lookup per request; benefit: logout really invalidates the session. Short access tokens (30 min) + rotating refresh tokens keep the revocation table small.
* **Token storage:** the SPA keeps the access **and refresh** tokens in `localStorage` for simplicity — readable by any XSS. An HttpOnly, Secure, SameSite cookie (+ CSRF protection) is stronger and is the first thing to change for production; React's default escaping and no `dangerouslySetInnerHTML` reduce the XSS surface meanwhile.
* **JSON policies vs. a full engine (OPA/Cedar):** a small, validated condition language keeps the rules readable and testable without a new service; it does not support arbitrary expressions or relationship traversal.
* **Integer IDs** over UUIDs: simpler and index-friendly; they are enumerable, which is why every access is policy-checked.
* **Plain CSS** instead of Tailwind to keep the build lean; drag-and-drop uses the native HTML5 API (no library), which is why cards also have a dropdown for touch devices.
* **WebSocket token in the query string:** browsers cannot send headers on a WebSocket. The token is short-lived and the app does not log it, but proxies may log URLs; a one-time ticket endpoint is the hardening step. Tokens are validated at connect time only.
* **Not implemented:** virus scanning / object storage for attachments (local disk volume only), a persistent record of policy denials, and e-mail digests/unsubscribe.

## CI/CD

`.github/workflows/ci.yml` runs on every push to `main` and on pull requests: backend tests on SQLite and PostgreSQL (with Redis), migration check, frontend tests and build, then a Docker image build. It does not deploy.

## Git history

Commits follow the progression: initialize project → models & migration → authentication → centralized PBAC + project/task APIs + tests → React client → Docker/CI → docs → tests + Postman → bonus features (refresh tokens, timeline/audit, email, jobs, Redis, WebSockets, Kanban).
