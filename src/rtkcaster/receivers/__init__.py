from __future__ import annotations

from .base import ReceiverBackend


def create_receiver_backend(
    config,
    state,
    loop,
    broadcast_queue,
    client_control_queue,
) -> ReceiverBackend:
    backend = config["receiver"]["backend"]

    if backend == "ublox_f9p":
        from .ublox_f9p import UbloxF9PBackend

        return UbloxF9PBackend(
            config=config,
            state=state,
            loop=loop,
            broadcast_queue=broadcast_queue,
            client_control_queue=client_control_queue,
        )

    raise ValueError(f"Unsupported receiver backend: {backend}")
