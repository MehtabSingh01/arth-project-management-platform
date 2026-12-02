import logging

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.authorization.policy_engine import is_allowed
from app.core.exceptions import AppError
from app.core.realtime import manager
from app.database.connection import get_db
from app.models import Project, ProjectMember
from app.services import auth_service

router = APIRouter(tags=["Realtime"])
logger = logging.getLogger("app.ws")


@router.websocket("/api/ws")
async def live_updates(websocket: WebSocket, token: str = Query(...), db: Session = Depends(get_db)):
    """Live project events.

    Connect:  ws://host/api/ws?token=<access_token>   (browsers cannot set headers on WebSockets)
    Server -> client: {"type": "ready", "projects": [ids]} then {"type": "event", ...} messages.
    Client -> server: {"action": "subscribe", "project_id": N} | {"action": "ping"}
    """

    def authenticate():
        try:
            user = auth_service.authenticate_token(db, token)
        except AppError:
            return None, []
        ids = list(db.scalars(select(ProjectMember.project_id).where(ProjectMember.user_id == user.id)))
        db.close()  # never hold a pooled DB connection for the lifetime of a socket
        return user, ids

    user, project_ids = await run_in_threadpool(authenticate)
    if user is None:
        await websocket.close(code=4401)  # unauthenticated
        return

    await websocket.accept()
    manager.register(websocket, user.id)
    for pid in project_ids:
        manager.subscribe(websocket, pid)
    await websocket.send_json({"type": "ready", "projects": project_ids})

    def may_view(project_id: int) -> bool:
        project = db.get(Project, project_id)
        allowed = bool(project) and is_allowed(user, "project.view", project)
        db.close()
        return allowed

    try:
        while True:
            msg = await websocket.receive_json()
            action = msg.get("action") if isinstance(msg, dict) else None
            if action == "ping":
                await websocket.send_json({"type": "pong"})
            elif action == "subscribe" and isinstance(msg.get("project_id"), int):
                if await run_in_threadpool(may_view, msg["project_id"]):
                    manager.subscribe(websocket, msg["project_id"])
                    await websocket.send_json({"type": "subscribed", "project_id": msg["project_id"]})
                else:
                    await websocket.send_json({"type": "error", "message": "Not allowed to subscribe to that project"})
            else:
                await websocket.send_json({"type": "error", "message": "Unknown message"})
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.debug("WebSocket closed with error", exc_info=True)
    finally:
        manager.disconnect(websocket)
