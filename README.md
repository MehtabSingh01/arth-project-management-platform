# ARTH Project Management Platform

A lightweight, Jira/Trello-inspired project management app: users register, create projects, add members, and manage tasks. All access decisions go through one **centralized, configurable Policy-Based Access Control (PBAC)** layer — there is no RBAC.

**Stack:** FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL · React 18 (Vite) · Docker Compose · GitHub Actions

---

## Quick start (Docker)

```bash
docker compose up --build
```

| Service | URL |
|---|---|
| Web app | http://localhost:3000 |
| API + Swagger UI | http://localhost:8000/docs (ReDoc: `/redoc`) |

Migrations run automatically when the backend container starts. Optional demo data:

```bash
docker compose exec backend python -m app.seed
# logins: alice@example.com / bob@example.com / carol@example.com — password: Passw0rd1
```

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
python -m pytest -q                       # all 84 tests, SQLite in-memory
python -m pytest -q -m unit               # 31 unit tests  - pure logic, no DB/HTTP
python -m pytest -q -m api                # 50 API tests   - one endpoint at a time via the FastAPI test client
python -m pytest -q -m integration        # 3 integration  - full workflow, token lifecycle, real Alembic migrations
TEST_DATABASE_URL=postgresql+psycopg2://user:pw@localhost/arth_test python -m pytest -q   # same suite on PostgreSQL
cd ../frontend && npm test                # validator unit tests (vitest)
```

* **Unit** (`test_unit.py`): password hashing, JWT tamper/expiry handling, every policy predicate, the full PBAC allow/deny matrix, schema validation.
* **API** (`test_auth.py`, `test_projects_tasks.py`, `test_pbac.py`): status codes, validation, response envelope, search/filter/pagination, data-leak checks, dashboard statistics.
* **Integration** (`test_integration.py`): register → invite → assign → progress → complete → remove member → delete, plus migrations applied/checked/reverted on a real database.
* **Manual API testing:** import `docs/ARTH.postman_collection.json` into Postman (set `baseUrl`, run Register → Login, the token and ids are saved automatically), or use Swagger at `/docs`.

CI runs the suite against both SQLite and PostgreSQL, checks migrations match the models (`alembic check`), builds the frontend and the Docker images.

---

## Architecture overview

```
React SPA ──HTTP/JSON──▶ routers ──▶ services ──▶ SQLAlchemy models ──▶ PostgreSQL
 (axios)                    │            │
                            │            └──────▶ authorization.authorize(user, action, resource)
                            └─ auth dependency (JWT)         ▲
                                                             └─ policies.json + predicates
```

```
backend/app/
├── core/           config (env), security (bcrypt, JWT), exceptions (central handlers), logging
├── database/       engine/session, declarative base
├── models/         User, Project, ProjectMember, Task, RevokedToken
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
```

* `status` / `priority` are strings guarded by `CHECK` constraints (avoids Postgres enum-migration pain).
* Indexes: `users.email` (unique), `projects.owner_id`, `project_members.project_id/user_id`, `tasks.project_id/status/priority/assignee_id` — only columns used in filters/joins.
* The owner automatically gets a `project_members` row, so "visible projects = my memberships" is a single rule.
* Schema is managed exclusively by Alembic (`backend/alembic/versions`); the app never calls `create_all`.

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

## API documentation

Interactive docs at `/docs`; a static export is committed at [`docs/openapi.json`](docs/openapi.json) (import into Postman via *Import → File*).

Every response uses one envelope: `{ "success": true, "message": "...", "data": ... }` or `{ "success": false, "message": "...", "errors": [{field, message}] | null }`.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/register` · `/login` · `/logout` | Register, log in (returns JWT), log out (revokes JWT) |
| GET | `/api/auth/me` | Current user |
| GET/POST | `/api/projects` | List my projects / create (creator becomes owner + member) |
| GET/PUT/DELETE | `/api/projects/{id}` | View / update / delete |
| GET/POST | `/api/projects/{id}/members` | List / add (by `user_id` or `email`) |
| DELETE | `/api/projects/{id}/members/{user_id}` | Remove member |
| GET/POST | `/api/projects/{id}/tasks` | List (filterable) / create task |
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
| `ACCESS_TOKEN_EXPIRE_MINUTES` | token lifetime | `60` |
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

* **Logout:** JWTs are stateless, so logout stores the token's `jti` in `revoked_tokens` and rejects it afterwards (rows are purged once expired). Cost: one extra indexed lookup per request; benefit: logout really invalidates the token. No refresh tokens (short 60-min lifetime instead).
* **Token storage:** the SPA keeps the JWT in `localStorage` for simplicity — readable by any XSS. An HttpOnly, Secure, SameSite cookie (+ CSRF protection) is stronger and is the first thing to change for production; React's default escaping and no `dangerouslySetInnerHTML` reduce the XSS surface meanwhile.
* **JSON policies vs. a full engine (OPA/Cedar):** a small, validated condition language keeps the rules readable and testable without a new service; it does not support arbitrary expressions or relationship traversal.
* **Integer IDs** over UUIDs: simpler and index-friendly; they are enumerable, which is why every access is policy-checked.
* **Plain CSS** instead of Tailwind to keep the build lean; **status dropdown** instead of drag-and-drop (bonus not attempted).
* **Not implemented (bonus):** refresh tokens, e-mail, WebSockets, audit timeline, Redis. Requests are logged and policy denials are logged, but there is no persistent audit table.

## Git history

Commits follow the progression: initialize project → models & migration → authentication → centralized PBAC + project/task APIs + tests → React client → Docker/CI → docs.
