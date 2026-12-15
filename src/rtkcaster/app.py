from __future__ import annotations

import asyncio
import logging
import signal

from .ntrip import NtripCaster
from .receivers import create_receiver_backend
from .state import SharedState
from .webapp import WebApplication


class CasterApplication:
    def __init__(self, config):
        self.config = config
        self.state = SharedState()

        self.loop = None
        self.broadcast_queue = None
        self.client_control_queue = None

        self.receiver = None
        self.ntrip = None
        self.web = None

    async def start(self):
        self.loop = asyncio.get_running_loop()

        self.broadcast_queue = asyncio.Queue(maxsize=1000)
        self.client_control_queue = asyncio.Queue(maxsize=50)

        self.receiver = create_receiver_backend(
            config=self.config,
            state=self.state,
            loop=self.loop,
            broadcast_queue=self.broadcast_queue,
            client_control_queue=self.client_control_queue,
        )

        self.ntrip = NtripCaster(
            config=self.config,
            state=self.state,
            broadcast_queue=self.broadcast_queue,
            client_control_queue=self.client_control_queue,
        )

        self.web = WebApplication(
            config=self.config,
            state=self.state,
            receiver=self.receiver,
        )

        self.receiver.start()
        await self.ntrip.start()
        await self.web.start()

        logging.info("RTK Caster started")

    async def stop(self):
        if self.receiver:
            self.receiver.stop()

        if self.ntrip:
            await self.ntrip.stop()

        if self.web:
            await self.web.stop()

    async def run_until_stopped(self):
        await self.start()

        stopped = asyncio.Event()
        loop = asyncio.get_running_loop()

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(
                    sig,
                    stopped.set,
                )
            except (NotImplementedError, RuntimeError):
                pass

        try:
            await stopped.wait()
        finally:
            await self.stop()
