"""asyncio TCP command server: framing, sessions, locks and dispatch."""

import asyncio
from contextlib import AsyncExitStack
from dataclasses import dataclass
import hmac
import itertools
import logging
import time

from .. import errors
from ..errors import CommandError
from . import commands, protocol, registry


log = logging.getLogger("mfdig.server")

OUTBOX_LIMIT = 64


@dataclass
class Reply:
    """Return this from a command to send raw bytes after the header."""

    result: dict
    payload: bytes | None = None


class Connection:
    _ids = itertools.count(1)

    def __init__(self, reader, writer):
        self.id = next(self._ids)
        self.reader = reader
        self.writer = writer
        self.peer = writer.get_extra_info("peername")
        self.outbox = asyncio.Queue(OUTBOX_LIMIT)
        self.closed = False
        self.in_flight = 0      # requests not yet answered
        self.sender = asyncio.create_task(self._send_loop(), name=f"send-{self.id}")

    def send(self, header, payload=None):
        if self.closed:
            return
        try:
            self.outbox.put_nowait(protocol.encode(header, payload))
        except asyncio.QueueFull:
            log.warning("client %s is not reading; closing", self.peer)
            self.close()

    async def _send_loop(self):
        try:
            while True:
                data = await self.outbox.get()
                self.writer.write(data)
                await self.writer.drain()
        except (ConnectionError, OSError):
            self.close()

    def close(self):
        if not self.closed:
            self.closed = True
            self.writer.close()


class Context:
    """What a command handler can reach."""

    def __init__(self, server, connection, request_id):
        self.server = server
        self.node = server.node
        self.connection = connection
        self.request_id = request_id
        self.log = logging.getLogger("mfdig.cmd")

    @property
    def config(self):
        return self.node.config

    @property
    def motion(self):
        return self.node.motion

    @property
    def camera(self):
        return self.node.camera

    @property
    def is_controller(self):
        return self.server.controller is self.connection


class CommandServer:
    def __init__(self, node):
        self.node = node
        self.config = node.config.server
        self.connections = set()
        self.controller = None
        self._server = None
        commands.load_all()
        node.add_listener(self.broadcast)

    async def start(self):
        self._server = await asyncio.start_server(self._handle, self.config.host, self.config.port)
        sockets = ", ".join(str(sock.getsockname()) for sock in self._server.sockets)
        log.info("command server listening on %s (%d commands)", sockets, len(registry.REGISTRY))
        return self._server

    @property
    def port(self):
        return self._server.sockets[0].getsockname()[1]

    async def close(self):
        # Connections first: since Python 3.12 wait_closed() also waits for
        # every connection, so a client left connected kept SIGTERM from
        # reaching node.shutdown() and the relay off.
        if self._server is not None:
            self._server.close()
        for connection in list(self.connections):
            connection.close()
        if self._server is not None:
            await self._server.wait_closed()

    # ---------------------------------------------------------------- events

    def broadcast(self, name, data):
        message = {"event": name, "data": data, "t": time.time()}
        for connection in list(self.connections):
            connection.send(message)

    # -------------------------------------------------------------- sessions

    def claim(self, connection, token):
        expected = self.config.auth_token
        if expected is not None and not (isinstance(token, str) and hmac.compare_digest(token, expected)):
            raise CommandError(errors.AUTH_FAILED, "session.claim needs the configured token")
        if self.controller is not None and self.controller is not connection:
            raise CommandError(errors.SESSION_HELD, "another client controls this node",
                               holder=str(self.controller.peer))
        if self.controller is not connection:
            self.controller = connection
            log.info("session claimed by %s", connection.peer)
            self.broadcast("session", {"claimed": True, "holder": str(connection.peer)})
        self._link(connection)
        return {"controller": True}

    def release(self, connection, reason="session released"):
        if self.controller is connection:
            self.controller = None
            log.info("session released by %s", connection.peer)
            self.broadcast("session", {"claimed": False})
            if self.node.supervisor is not None:
                self.node.supervisor.link_lost(reason)
        return {"controller": False}

    def _link(self, connection):
        """The server link (DN-MFDIG-16 5): the session holder sent a request or
        got a reply. It is lost on disconnect, release, or link_timeout_s with
        no request and none in flight."""
        if self.node.supervisor is not None and self.controller is connection:
            self.node.supervisor.link_activity(busy=connection.in_flight > 0)

    # ------------------------------------------------------------ connection

    async def _handle(self, reader, writer):
        connection = Connection(reader, writer)
        self.connections.add(connection)
        log.info("client %s connected", connection.peer)
        tasks = set()
        try:
            while not connection.closed:
                header = await protocol.read_message(reader, self.config.max_header_bytes)
                task = asyncio.create_task(self._dispatch(connection, header))
                tasks.add(task)
                task.add_done_callback(tasks.discard)
        except protocol.ProtocolError as error:
            log.warning("protocol error from %s: %s", connection.peer, error)
            try:
                writer.write(protocol.encode(
                    {"id": None, "ok": False, "error": {"code": errors.BAD_REQUEST, "message": str(error)}}))
                await asyncio.wait_for(writer.drain(), 2)
            except (ConnectionError, OSError, TimeoutError):
                pass
        except (asyncio.IncompleteReadError, ConnectionError, OSError):
            pass
        finally:
            await self._disconnected(connection)

    async def _disconnected(self, connection):
        self.connections.discard(connection)
        log.info("client %s disconnected", connection.peer)
        if self.controller is connection:
            self.release(connection, "client disconnected")
            if self.node.motion.moving and not self.node.job_running:
                # Watchdog: the client that started this motion can no longer stop it.
                # A running job pauses after the move in flight instead (DN-MFDIG-16 11).
                log.warning("controlling client dropped during motion; stopping")
                try:
                    await self.node.motion.stop("controlling client disconnected")
                except CommandError as error:
                    log.error("watchdog stop failed: %s", error.message)
        connection.close()
        connection.sender.cancel()

    async def _dispatch(self, connection, header):
        request_id = header.get("id")
        name = header.get("cmd")
        started = time.monotonic()
        payload = None
        connection.in_flight += 1
        self._link(connection)
        try:
            if not isinstance(name, str):
                raise CommandError(errors.BAD_REQUEST, "request needs a string 'cmd'")
            if not isinstance(request_id, (int, str)) and request_id is not None:
                raise CommandError(errors.BAD_REQUEST, "'id' must be an integer or string")
            cmd = registry.REGISTRY.get(name)
            if cmd is None:
                raise CommandError(errors.UNKNOWN_COMMAND, f"no command named {name!r}")
            params = registry.validate(cmd, header.get("params"))
            if cmd.control and self.controller is not connection:
                raise CommandError(errors.NOT_CONTROLLER, f"{name} needs the session; send session.claim first")
            for requirement in cmd.requires:
                self.node.check(requirement)
            context = Context(self, connection, request_id)
            async with AsyncExitStack() as stack:
                for lock in cmd.locks:
                    await stack.enter_async_context(self.node.locks[lock])
                result = await cmd.function(context, **params)
            if isinstance(result, Reply):
                result, payload = result.result, result.payload
            response = {"id": request_id, "ok": True, "result": result}
        except CommandError as error:
            response = {"id": request_id, "ok": False, "error": error.to_wire()}
        except Exception as error:  # a bug: report it without killing the server
            log.exception("command %s failed", name)
            response = {"id": request_id, "ok": False,
                        "error": {"code": errors.INTERNAL, "message": f"{type(error).__name__}: {error}"}}
        connection.in_flight -= 1
        self._link(connection)
        elapsed_ms = (time.monotonic() - started) * 1000
        outcome = "ok" if response["ok"] else response["error"]["code"]
        log.info("id=%s cmd=%s %s %.1f ms", request_id, name, outcome, elapsed_ms)
        connection.send(response, payload)
