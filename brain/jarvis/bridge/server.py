"""WebSocket server on 127.0.0.1 only, requiring a secret token.

Supports request/response: send a message and wait for a reply,
correlated by task_id.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import os
import stat
from pathlib import Path
from typing import Callable, Optional, Set
import websockets


class BridgeServer:
    """WebSocket server that listens on 127.0.0.1 only and requires a secret token.

    The token is loaded from a file with owner-only permissions.

    Supports request/response via send_request(): send a message to the
    connected body and wait for the matching reply, correlated by task_id.
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8765,
        token_file: Optional[str | Path] = None,
        token: Optional[str] = None,
        on_message: Optional[Callable[[dict], asyncio.Future | None]] = None,
    ) -> None:
        self.host = host
        self.port = port
        self.token = token
        self.token_file = Path(token_file) if token_file else None
        self.on_message = on_message
        self._server: Optional[websockets.server.WebSocketServer] = None
        self._clients: Set[websockets.server.WebSocketServerProtocol] = set()
        self._running = False
        self._pending_requests: dict[str, asyncio.Future] = {}

    async def _resolve_token(self) -> str:
        """Resolve the secret token from file or direct value."""
        if self.token is not None:
            return self.token
        if self.token_file is not None and self.token_file.exists():
            return self.token_file.read_text().strip()
        raise RuntimeError("No bridge secret token configured")

    async def _authenticate(self, websocket) -> bool:
        """Check that the first message is a valid hello with the right token."""
        try:
            message = await asyncio.wait_for(websocket.recv(), timeout=10.0)
        except (asyncio.TimeoutError, websockets.exceptions.ConnectionClosed):
            return False

        try:
            data = json.loads(message)
            token = data.get("token", "")
        except (json.JSONDecodeError, AttributeError):
            return False

        try:
            expected = await self._resolve_token()
        except RuntimeError:
            return False

        return isinstance(token, str) and hmac.compare_digest(token.encode(), expected.encode())

    async def _handler(self, websocket) -> None:
        """Handle a single client connection."""
        authenticated = await self._authenticate(websocket)
        if not authenticated:
            try:
                await websocket.close(code=4001, reason="invalid or missing token")
            except Exception:  # noqa: BLE001
                pass
            return

        self._clients.add(websocket)
        try:
            async for message in websocket:
                try:
                    data = json.loads(message)
                except json.JSONDecodeError:
                    continue

                if not isinstance(data, dict):
                    continue

                # If this is a reply to a pending request, resolve the future
                task_id = data.get("task_id")
                if task_id and task_id in self._pending_requests:
                    fut = self._pending_requests.pop(task_id)
                    if not fut.done():
                        fut.set_result(data)

                if self.on_message is not None:
                    result = self.on_message(data)
                    if result is not None:
                        await result
        except websockets.exceptions.ConnectionClosed:
            pass
        finally:
            self._clients.discard(websocket)

    async def start(self) -> None:
        """Start the WebSocket server on 127.0.0.1."""
        token = await self._resolve_token()
        # Verify token file permissions if applicable
        if self.token_file is not None and self.token_file.exists():
            mode = stat.S_IMODE(self.token_file.stat().st_mode)
            if mode & 0o077:
                raise PermissionError(
                    f"Token file {self.token_file} has group/other permissions ({oct(mode)}). "
                    "Must be owner-only (0600 or stricter)."
                )

        self._server = await websockets.serve(
            self._handler, self.host, self.port
        )
        self._running = True

    async def stop(self) -> None:
        """Stop the WebSocket server."""
        # Reject all pending requests
        for fut in self._pending_requests.values():
            if not fut.done():
                fut.set_exception(RuntimeError("Bridge server shutting down"))
        self._pending_requests.clear()

        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        self._running = False
        for client in list(self._clients):
            try:
                await client.close(code=1001, reason="server shutting down")
            except Exception:  # noqa: BLE001
                pass
        self._clients.clear()

    async def broadcast(self, message: dict) -> None:
        """Send a message to all connected clients."""
        payload = json.dumps(message)
        disconnected = []
        for client in list(self._clients):
            try:
                await client.send(payload)
            except websockets.exceptions.ConnectionClosed:
                disconnected.append(client)
        for client in disconnected:
            self._clients.discard(client)

    async def send_request(self, message: dict, timeout: float = 30.0) -> Optional[dict]:
        """Send a request to the connected body and wait for the reply.

        The reply is correlated by task_id. Returns the reply dict, or None
        if no body is connected or the request times out.
        """
        task_id = message.get("task_id")
        if not self._clients:
            return None

        fut: asyncio.Future = asyncio.get_event_loop().create_future()
        if task_id:
            self._pending_requests[task_id] = fut

        payload = json.dumps(message)
        disconnected = []
        for client in list(self._clients):
            try:
                await client.send(payload)
            except websockets.exceptions.ConnectionClosed:
                disconnected.append(client)
        for client in disconnected:
            self._clients.discard(client)

        if not task_id:
            return None

        try:
            return await asyncio.wait_for(fut, timeout=timeout)
        except asyncio.TimeoutError:
            self._pending_requests.pop(task_id, None)
            return None

    @property
    def running(self) -> bool:
        return self._running

    @property
    def connected_count(self) -> int:
        return len(self._clients)


def create_token_file(path: str | Path) -> str:
    """Create a token file with owner-only permissions and return the token.

    Safe to call multiple times; returns existing token if file exists.
    """
    import secrets

    path = Path(path)
    if path.exists():
        return path.read_text().strip()

    token = secrets.token_urlsafe(32)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(token)
    # Owner-only permissions (0600)
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    return token