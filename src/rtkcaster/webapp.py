from __future__ import annotations

import asyncio
import importlib.resources
import socket

from aiohttp import web

from .auth import basic_auth_ok
from .network import list_ipv4_interfaces


class WebApplication:
    def __init__(
        self,
        config,
        state,
        receiver,
    ):
        self.config = config
        self.state = state
        self.receiver = receiver
        self.runner = None

    @web.middleware
    async def auth_middleware(self, request, handler):
        cfg = self.config["web"]

        if not basic_auth_ok(
            request.headers.get("Authorization"),
            cfg["username"],
            cfg["password"],
        ):
            return web.Response(
                status=401,
                headers={
                    "WWW-Authenticate":
                        'Basic realm="RTK Caster Admin"'
                },
                text="Authentication required\n",
            )

        return await handler(request)

    async def index(self, request):
        page = importlib.resources.files(
            "rtkcaster.web"
        ).joinpath("index.html")

        return web.Response(
            text=page.read_text(encoding="utf-8"),
            content_type="text/html",
        )

    async def api_status(self, request):
        snapshot = self.state.snapshot(self.config)
        snapshot["interfaces"] = list_ipv4_interfaces()
        return web.json_response(snapshot)

    async def api_ntrip_details(self, request):
        web_cfg = self.config["web"]
        ntrip = self.config["ntrip"]

        result = {
            "hostname": socket.gethostname(),
            "interfaces": list_ipv4_interfaces(),
            "port": ntrip["port"],
            "mountpoint": ntrip["mountpoint"],
            "username": None,
            "password": None,
            "credentials_revealed": False,
        }

        if web_cfg.get(
            "allow_ntrip_credential_reveal",
            False,
        ):
            result.update({
                "username": ntrip["username"],
                "password": ntrip["password"],
                "credentials_revealed": True,
            })

        return web.json_response(result)

    async def api_start_survey(self, request):
        try:
            body = await request.json()
        except Exception:
            body = {}

        survey_cfg = self.config["receiver"]["survey"]

        duration = int(
            body.get(
                "minimum_duration_seconds",
                survey_cfg["minimum_duration_seconds"],
            )
        )

        accuracy = float(
            body.get(
                "accuracy_limit_m",
                survey_cfg["accuracy_limit_m"],
            )
        )

        # Runtime change only. Edit config.json for persistent defaults.
        survey_cfg["minimum_duration_seconds"] = duration
        survey_cfg["accuracy_limit_m"] = accuracy

        future = self.receiver.submit(
            "start_survey",
            duration_seconds=duration,
            accuracy_limit_m=accuracy,
        )

        try:
            result = await asyncio.wait_for(
                asyncio.wrap_future(future),
                timeout=12,
            )
            return web.json_response(result)
        except Exception as exc:
            return web.json_response(
                {"ok": False, "error": str(exc)},
                status=500,
            )

    async def api_stop_survey(self, request):
        future = self.receiver.submit("stop_survey")

        try:
            result = await asyncio.wait_for(
                asyncio.wrap_future(future),
                timeout=8,
            )
            return web.json_response(result)
        except Exception as exc:
            return web.json_response(
                {"ok": False, "error": str(exc)},
                status=500,
            )

    async def start(self):
        app = web.Application(
            middlewares=[self.auth_middleware]
        )

        app.router.add_get("/", self.index)
        app.router.add_get("/api/status", self.api_status)
        app.router.add_get(
            "/api/ntrip-details",
            self.api_ntrip_details,
        )
        app.router.add_post(
            "/api/survey/start",
            self.api_start_survey,
        )
        app.router.add_post(
            "/api/survey/stop",
            self.api_stop_survey,
        )

        self.runner = web.AppRunner(app)
        await self.runner.setup()

        cfg = self.config["web"]
        site = web.TCPSite(
            self.runner,
            cfg["bind"],
            int(cfg["port"]),
        )
        await site.start()

        logging_host = cfg["bind"]
        print(
            f"Web UI listening on "
            f"{logging_host}:{cfg['port']}"
        )

    async def stop(self):
        if self.runner:
            await self.runner.cleanup()
