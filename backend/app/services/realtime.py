"""WebSocket connection registry and broadcast, per event."""
import logging
from collections import defaultdict

from fastapi import WebSocket

log = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self) -> None:
        self._conns: dict[int, set[WebSocket]] = defaultdict(set)

    async def connect(self, event_id: int, ws: WebSocket) -> None:
        await ws.accept()
        self._conns[event_id].add(ws)

    def disconnect(self, event_id: int, ws: WebSocket) -> None:
        conns = self._conns.get(event_id)
        if conns is None:
            return
        conns.discard(ws)
        if not conns:
            self._conns.pop(event_id, None)

    async def broadcast(self, event_id: int, message: dict) -> None:
        for ws in list(self._conns.get(event_id, ())):
            try:
                await ws.send_json(message)
            except Exception:  # dead or closing socket: drop it, keep going
                log.info("Dropping dead WebSocket for event %s", event_id)
                self.disconnect(event_id, ws)


manager = ConnectionManager()
