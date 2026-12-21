"""/ws/events/{event_id}: live notifications."""
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.realtime import manager

router = APIRouter()


@router.websocket("/ws/events/{event_id}")
async def event_socket(ws: WebSocket, event_id: int):
    await manager.connect(event_id, ws)
    try:
        while True:
            await ws.receive_text()  # client messages are ignored
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(event_id, ws)
