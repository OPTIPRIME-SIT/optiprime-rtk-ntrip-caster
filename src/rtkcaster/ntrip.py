from __future__ import annotations

import asyncio
import logging

from .auth import basic_auth_ok


class NtripCaster:
    def __init__(
        self,
        config,
        state,
        broadcast_queue: asyncio.Queue,
        client_control_queue: asyncio.Queue,
    ):
        self.config = config
        self.state = state
        self.broadcast_queue = broadcast_queue
        self.client_control_queue = client_control_queue

        self.server = None
        self.client_writers = set()
        self.tasks = []

    def _source_table(self) -> bytes:
        mountpoint = self.config["ntrip"]["mountpoint"]

        return (
            f"STR;{mountpoint};"
            "Survey-aware direct RTCM relay;"
            "RTCM 3;"
            "1005,1074,1084,1094,1124,1230;"
            "2;GPS+GLO+GAL+BDS;"
            "RTKCaster;N/A;0.00;0.00;0;0;"
            "RTKCaster;none;B;N;0;\r\n"
            "ENDSOURCETABLE\r\n"
        ).encode("ascii")

    async def _read_headers(self, reader):
        lines = []

        while len(lines) < 64:
            line = await asyncio.wait_for(
                reader.readline(),
                timeout=10,
            )

            if line in (b"", b"\r\n", b"\n"):
                break

            lines.append(
                line.decode("latin-1").strip()
            )

        return lines

    async def _handle_client(self, reader, writer):
        peer = writer.get_extra_info("peername")
        peer_text = str(peer)

        try:
            headers = await self._read_headers(reader)

            if not headers:
                return

            parts = headers[0].split()

            if (
                len(parts) < 2
                or parts[0].upper() != "GET"
            ):
                writer.write(
                    b"HTTP/1.1 400 Bad Request\r\n"
                    b"Connection: close\r\n\r\n"
                )
                await writer.drain()
                return

            path = parts[1]

            header_map = {}
            for line in headers[1:]:
                if ":" not in line:
                    continue
                key, value = line.split(":", 1)
                header_map[key.strip().lower()] = value.strip()

            if path in ("/", ""):
                body = self._source_table()
                writer.write(
                    b"SOURCETABLE 200 OK\r\n"
                    b"Server: RTKCaster\r\n"
                    b"Content-Type: text/plain\r\n"
                    + f"Content-Length: {len(body)}\r\n".encode()
                    + b"Connection: close\r\n\r\n"
                    + body
                )
                await writer.drain()
                return

            ntrip = self.config["ntrip"]
            expected_path = "/" + ntrip["mountpoint"]

            if path != expected_path:
                writer.write(
                    b"HTTP/1.1 404 Not Found\r\n"
                    b"Connection: close\r\n\r\n"
                )
                await writer.drain()
                return

            if not basic_auth_ok(
                header_map.get("authorization"),
                ntrip["username"],
                ntrip["password"],
            ):
                writer.write(
                    b"HTTP/1.1 401 Unauthorized\r\n"
                    b'WWW-Authenticate: Basic realm="RTK Caster"\r\n'
                    b"Connection: close\r\n\r\n"
                )
                await writer.drain()
                return

            with self.state.lock:
                ready = self.state.stream_ready

            if not ready:
                writer.write(
                    b"HTTP/1.1 503 Service Unavailable\r\n"
                    b"Retry-After: 5\r\n"
                    b"Connection: close\r\n\r\n"
                    b"Base survey not ready\r\n"
                )
                await writer.drain()
                return

            # NTRIP v1-style data response, supported by common clients.
            writer.write(
                b"ICY 200 OK\r\n"
                b"Server: RTKCaster\r\n"
                b"\r\n"
            )
            await writer.drain()

            with self.state.lock:
                self.state.ntrip_clients[id(writer)] = peer_text

            self.client_writers.add(writer)

            logging.info(
                "NTRIP client connected: %s",
                peer_text,
            )

            # NTRIP clients may send GGA upstream. We currently discard it.
            while not reader.at_eof():
                data = await reader.read(512)
                if not data:
                    break

        except (
            asyncio.TimeoutError,
            ConnectionError,
            OSError,
        ):
            pass

        except Exception:
            logging.exception("NTRIP client handler error")

        finally:
            self.client_writers.discard(writer)

            with self.state.lock:
                self.state.ntrip_clients.pop(
                    id(writer),
                    None,
                )

            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

            logging.info(
                "NTRIP client disconnected: %s",
                peer_text,
            )

    async def broadcaster(self):
        while True:
            raw = await self.broadcast_queue.get()

            with self.state.lock:
                ready = self.state.stream_ready

            # Prevent stale queued RTCM from leaking after the gate closes.
            if not ready:
                continue

            dead = []

            for writer in list(self.client_writers):
                try:
                    writer.write(raw)
                    await asyncio.wait_for(
                        writer.drain(),
                        timeout=2,
                    )
                except Exception:
                    dead.append(writer)

            for writer in dead:
                self.client_writers.discard(writer)
                with self.state.lock:
                    self.state.ntrip_clients.pop(
                        id(writer),
                        None,
                    )
                try:
                    writer.close()
                except Exception:
                    pass

    async def drop_all_clients(self, reason: str):
        writers = list(self.client_writers)

        if writers:
            logging.warning(
                "Dropping %s NTRIP client(s): %s",
                len(writers),
                reason,
            )

        for writer in writers:
            self.client_writers.discard(writer)

            with self.state.lock:
                self.state.ntrip_clients.pop(
                    id(writer),
                    None,
                )

            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    async def client_control_worker(self):
        while True:
            command = await self.client_control_queue.get()

            if command.get("action") == "drop_clients":
                await self.drop_all_clients(
                    command.get(
                        "reason",
                        "RTCM stream invalidated",
                    )
                )

    async def start(self):
        cfg = self.config["ntrip"]

        self.server = await asyncio.start_server(
            self._handle_client,
            cfg["bind"],
            int(cfg["port"]),
        )

        self.tasks = [
            asyncio.create_task(self.broadcaster()),
            asyncio.create_task(
                self.client_control_worker()
            ),
        ]

        logging.info(
            "NTRIP listening on %s:%s/%s",
            cfg["bind"],
            cfg["port"],
            cfg["mountpoint"],
        )

    async def stop(self):
        await self.drop_all_clients(
            "RTK Caster shutting down"
        )

        if self.server:
            self.server.close()
            await self.server.wait_closed()

        for task in self.tasks:
            task.cancel()
