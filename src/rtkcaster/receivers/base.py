from __future__ import annotations

from abc import ABC, abstractmethod
from concurrent.futures import Future


class ReceiverBackend(ABC):
    """
    Host-independent receiver backend contract.

    The NTRIP/web layers know nothing about USB device names or UBX.
    A backend owns the receiver transport and publishes raw RTCM frames.
    """

    @abstractmethod
    def start(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def stop(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def submit(self, command: str, **kwargs) -> Future:
        raise NotImplementedError
