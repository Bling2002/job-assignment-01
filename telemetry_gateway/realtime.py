from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Protocol

from fastapi import WebSocket

from telemetry_gateway.models import DeviceState


class StatePublisher(Protocol):
    async def publish(self, state: DeviceState) -> None: ...


@dataclass(slots=True)
class _ClientConnection:
    websocket: WebSocket
    queue: asyncio.Queue[dict[str, Any]]
    sender: asyncio.Task[None] | None = None
    close_code: int = 1000


class RealtimeHub:
    def __init__(self, max_queue_size: int = 64) -> None:
        if max_queue_size <= 0:
            raise ValueError("max_queue_size must be positive")
        self._max_queue_size = max_queue_size
        self._clients: dict[WebSocket, _ClientConnection] = {}

    async def connect(self, client: WebSocket) -> None:
        await client.accept()
        connection = _ClientConnection(
            websocket=client,
            queue=asyncio.Queue(maxsize=self._max_queue_size),
        )
        self._clients[client] = connection
        connection.sender = asyncio.create_task(self._send_messages(connection))

    def disconnect(self, client: WebSocket) -> None:
        connection = self._clients.pop(client, None)
        if connection is not None and connection.sender is not None:
            connection.sender.cancel()

    async def publish(self, state: DeviceState) -> None:
        message = {"type": "device.state.changed", "data": state.to_api()}
        for connection in tuple(self._clients.values()):
            try:
                connection.queue.put_nowait(message)
            except asyncio.QueueFull:
                self._drop_slow_client(connection)

    async def _send_messages(self, connection: _ClientConnection) -> None:
        try:
            while True:
                message = await connection.queue.get()
                await connection.websocket.send_json(message)
        except asyncio.CancelledError:
            raise
        except Exception:
            connection.close_code = 1011
        finally:
            current = self._clients.get(connection.websocket)
            if current is connection:
                self._clients.pop(connection.websocket, None)
            try:
                await connection.websocket.close(code=connection.close_code)
            except Exception:
                pass

    def _drop_slow_client(self, connection: _ClientConnection) -> None:
        current = self._clients.get(connection.websocket)
        if current is not connection:
            return
        self._clients.pop(connection.websocket, None)
        connection.close_code = 1013
        if connection.sender is not None:
            connection.sender.cancel()

    @property
    def size(self) -> int:
        return len(self._clients)
