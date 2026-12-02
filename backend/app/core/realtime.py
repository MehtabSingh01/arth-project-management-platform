"""WebSocket connection manager: one "room" per project.

Authorization model
  * A socket is authenticated once, at connect, with the same JWT as the REST API.
  * It is subscribed only to projects its user is a member of (re-checked with the
    `project.view` policy for explicit subscribe requests).
  * Removing a member (or deleting a project) unsubscribes them immediately, so
    live updates stop at the same moment REST access does.

Scope: connections live in this process's memory, so run a single API worker (as the
Dockerfile does) or add Redis pub/sub to fan out between workers.
"""
import asyncio
import logging
from collections import defaultdict

from fastapi import WebSocket

logger = logging.getLogger("app.realtime")


class ConnectionManager:
    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.rooms: dict[int, set[WebSocket]] = defaultdict(set)
        self.sockets: dict[WebSocket, int] = {}  # socket -> user_id

    # --- async API (called from the websocket handler) -----------------------------
    def register(self, ws: WebSocket, user_id: int) -> None:
        self.sockets[ws] = user_id

    def subscribe(self, ws: WebSocket, project_id: int) -> None:
        self.rooms[project_id].add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self.sockets.pop(ws, None)
        for room in self.rooms.values():
            room.discard(ws)

    async def _send(self, ws: WebSocket, payload: dict) -> None:
        try:
            await ws.send_json(payload)
        except Exception:
            self.disconnect(ws)

    async def _broadcast(self, project_id: int, payload: dict) -> None:
        for ws in list(self.rooms.get(project_id, ())):
            await self._send(ws, payload)

    # --- thread-safe API (called from sync request handlers) ---------------------
    def _submit(self, coro_fn, *args) -> None:
        if self.loop is None or not self.loop.is_running():
            return
        asyncio.run_coroutine_threadsafe(coro_fn(*args), self.loop)

    def publish(self, project_id: int, payload: dict) -> None:
        self._submit(self._broadcast, project_id, payload)

    def _subscribe_user(self, project_id: int, user_id: int) -> None:
        for ws, uid in list(self.sockets.items()):
            if uid == user_id:
                self.rooms[project_id].add(ws)

    def _unsubscribe_user(self, project_id: int, user_id: int) -> None:
        for ws in list(self.rooms.get(project_id, ())):
            if self.sockets.get(ws) == user_id:
                self.rooms[project_id].discard(ws)

    def _close_room(self, project_id: int) -> None:
        self.rooms.pop(project_id, None)

    # these run on the event loop so set mutation is single-threaded
    def subscribe_user(self, project_id: int, user_id: int) -> None:
        self._submit(self._run, self._subscribe_user, project_id, user_id)

    def unsubscribe_user(self, project_id: int, user_id: int) -> None:
        self._submit(self._run, self._unsubscribe_user, project_id, user_id)

    def close_room(self, project_id: int) -> None:
        self._submit(self._run, self._close_room, project_id)

    @staticmethod
    async def _run(fn, *args) -> None:
        fn(*args)


manager = ConnectionManager()
