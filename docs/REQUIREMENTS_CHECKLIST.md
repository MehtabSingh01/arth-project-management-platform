# Requirement Checklist (Phase 1 deliverable)

Status: **Pending** · **In Progress** · **Completed**

## Authentication
| Requirement | Status | Where |
|---|---|---|
| User registration | Completed | `POST /api/auth/register`, `routers/auth.py`, `services/auth_service.py` |
| User login | Completed | `POST /api/auth/login` |
| User logout | Completed | `POST /api/auth/logout` (token revoked server-side via `revoked_tokens`) |
| Password hashing | Completed | bcrypt, `core/security.py` |
| JWT generation | Completed | claims: `sub`, `iat`, `exp`, `jti` |
| JWT validation | Completed | `routers/deps.py` → `auth_service.authenticate_token` |
| Protected APIs | Completed | all `/api/*` except register/login; tested in `test_requires_auth_everywhere` |

## Project Management
| Requirement | Status | Where |
|---|---|---|
| Create project | Completed | `POST /api/projects` (owner auto-added as member) |
| View projects | Completed | `GET /api/projects`, `GET /api/projects/{id}` (members only) |
| Update project | Completed | `PUT /api/projects/{id}` |
| Delete project | Completed | `DELETE /api/projects/{id}` (cascades members + tasks) |
| Add project members | Completed | `POST /api/projects/{id}/members` (by id or email) |
| Remove project members | Completed | `DELETE /api/projects/{id}/members/{user_id}` |

## Task Management
| Requirement | Status | Where |
|---|---|---|
| Create task | Completed | `POST /api/projects/{id}/tasks` |
| View tasks | Completed | `GET /api/projects/{id}/tasks`, `GET /api/tasks/{id}` |
| Update task | Completed | `PUT` / `PATCH /api/tasks/{id}` |
| Delete task | Completed | `DELETE /api/tasks/{id}` |
| Search tasks | Completed | `GET /api/tasks?search=` (title + description) |
| Filter by status | Completed | `?status=` |
| Filter by priority | Completed | `?priority=` |
| Paginate task listings | Completed | `?page=&limit=` → items, page, limit, total, total_pages |
| Assign tasks | Completed | `assignee_id` (must be a project member) |
| Update task status | Completed | `PATCH` status; dropdown on the task page |

## Authorization (PBAC)
| Requirement | Status | Policy id in `policies.json` |
|---|---|---|
| Project visibility policy | Completed | `project.view` |
| Project update policy | Completed | `project.update` |
| Project deletion policy | Completed | `project.delete` |
| Task creation policy | Completed | `task.create` |
| Task update policy | Completed | `task.update` |
| Task deletion policy | Completed | `task.delete` |
| Task completion policy | Completed | `task.complete` |
| Configurable policies (bonus) | Completed | JSON-driven engine, `authorization/policy_engine.py` |

## Frontend
| Requirement | Status | Where |
|---|---|---|
| Registration page | Completed | `pages/AuthPages.jsx` |
| Login page | Completed | `pages/AuthPages.jsx` |
| Dashboard | Completed | `pages/DashboardPage.jsx` (5 required stats + recent projects/tasks) |
| Project listing | Completed | `pages/ProjectsPage.jsx` |
| Project details | Completed | `pages/ProjectDetailPage.jsx` (members, tasks, owner actions) |
| Task details | Completed | `pages/TaskDetailPage.jsx` |
| Forms and validation | Completed | `components/Forms.jsx`, `utils/validators.js` |
| Loading and error states | Completed | `components/ui.jsx` (spinner, empty, error, toasts) |
| Status change via dropdown | Completed | task page + each board card |
| Drag-and-drop status (bonus) | Completed | Kanban board, `components/KanbanBoard.jsx` |
| Live updates + "Live" indicator | Completed | `context/RealtimeContext.jsx` |
| Activity timeline panel | Completed | `components/ActivityTimeline.jsx` |

## Engineering
| Requirement | Status | Where |
|---|---|---|
| Database migrations | Completed | `backend/alembic/versions/0001_initial_schema.py` |
| REST APIs | Completed | Swagger at `/docs`, export in `docs/openapi.json` |
| Centralized exception handling | Completed | `core/exceptions.py` |
| Logging | Completed | `core/logging.py`, request + policy-denial logs |
| Docker | Completed | `backend/Dockerfile`, `frontend/Dockerfile` |
| Docker Compose | Completed | `docker-compose.yml` (db, backend, frontend) |
| Tests | Completed | 132 backend (37 unit, 91 API, 4 integration) + 9 frontend (vitest) |
| Postman collection | Completed | `docs/ARTH.postman_collection.json` |
| CI/CD (bonus) | Completed | `.github/workflows/ci.yml` |
| README | Completed | `README.md` |
| GitHub repository | **Pending** | Git history is ready locally; you still need to create the GitHub repo and push |

## Bonus features (assignment's bonus list)
| Bonus | Status | Where |
|---|---|---|
| Configurable PBAC engine | Completed | `authorization/policies.json` + `policy_engine.py` |
| GitHub Actions CI/CD | Completed | `.github/workflows/ci.yml` |
| Integration tests | Completed | `tests/test_integration.py`, `tests/test_redis_real.py` |
| Drag-and-drop status updates | Completed | `frontend/src/components/KanbanBoard.jsx` |
| Refresh tokens (rotation, reuse detection, revocation) | Completed | `services/auth_service.py`, `POST /api/auth/refresh` |
| Activity timeline | Completed | `GET /api/projects/{id}/activity`, `services/activity_service.py` |
| Audit logging (with paging) | Completed | `activity_events`; `GET /api/auth/audit` (paginated, filterable), My Activity page |
| Email notifications | Completed | `services/notification_service.py` (added to project, task assigned, deadline approaching) |
| Background jobs | Completed | `core/background.py`, `core/scheduler.py` |
| Redis caching | Completed | `core/cache.py` (dashboard stats, invalidation, fallback) |
| WebSockets for live task updates | Completed | `routers/ws.py`, `core/realtime.py` |
| File attachments | Completed | `routers/attachments.py`, `services/attachment_service.py`, `core/storage.py`, PBAC `attachment.*`, uploads volume |
