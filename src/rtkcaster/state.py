from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from typing import Any


class SharedState:
    """Thread-safe runtime state shared by receiver, web and NTRIP layers."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.started_at = time.time()

        self.receiver_connected = False
        self.receiver_waiting = True
        self.receiver_error = None
        self.receiver_port = None
        self.receiver_backend = None
        self.receiver_connect_count = 0
        self.receiver_disconnect_count = 0
        self.last_receiver_connected_at = None
        self.last_receiver_disconnected_at = None
        self.last_recovery_reason = "Waiting for receiver"

        self.fix_type = None
        self.satellites = None
        self.lat = None
        self.lon = None
        self.hacc_m = None

        self.satellite_detail: list[dict[str, Any]] = []
        self.satellite_detail_updated_at = None

        self.survey_active = False
        self.survey_valid = False
        self.survey_duration_s = 0
        self.survey_accuracy_m = None
        self.survey_started_at = None
        self.survey_completed_at = None

        self.fresh_1005 = False
        self.stream_ready = False

        self.base_lat = None
        self.base_lon = None
        self.base_height_m = None
        self.station_id = None
        self.base_updated_at = None

        self.rtcm_counts = defaultdict(int)
        self.rtcm_last_seen: dict[str, float] = {}
        self.rtcm_times = defaultdict(lambda: deque(maxlen=3000))

        self.ntrip_clients: dict[int, str] = {}

    def mark_receiver_connected(
        self,
        backend: str,
        port: str,
    ) -> None:
        with self.lock:
            self.receiver_connected = True
            self.receiver_waiting = False
            self.receiver_error = None
            self.receiver_port = port
            self.receiver_backend = backend
            self.receiver_connect_count += 1
            self.last_receiver_connected_at = time.time()
            self.last_recovery_reason = "Receiver connected"

    def mark_receiver_lost(self, error: str | None = None) -> None:
        now = time.time()
        with self.lock:
            was_connected = self.receiver_connected

            self.receiver_connected = False
            self.receiver_waiting = True
            self.receiver_error = error
            self.receiver_port = None

            if was_connected:
                self.receiver_disconnect_count += 1
                self.last_receiver_disconnected_at = now

            self.last_recovery_reason = error or "Receiver unavailable"
            self._invalidate_base_session_locked()
            self._clear_navigation_locked()

    def reset_for_new_survey(self) -> None:
        with self.lock:
            self._invalidate_base_session_locked()
            self.survey_started_at = time.time()
            self.rtcm_counts = defaultdict(int)
            self.rtcm_last_seen = {}
            self.rtcm_times = defaultdict(lambda: deque(maxlen=3000))

    def _invalidate_base_session_locked(self) -> None:
        self.survey_active = False
        self.survey_valid = False
        self.survey_duration_s = 0
        self.survey_accuracy_m = None
        self.survey_started_at = None
        self.survey_completed_at = None

        self.fresh_1005 = False
        self.stream_ready = False

        self.base_lat = None
        self.base_lon = None
        self.base_height_m = None
        self.station_id = None
        self.base_updated_at = None

    def _clear_navigation_locked(self) -> None:
        self.fix_type = None
        self.satellites = None
        self.lat = None
        self.lon = None
        self.hacc_m = None
        self.satellite_detail = []
        self.satellite_detail_updated_at = None

    def snapshot(self, config: dict[str, Any]) -> dict[str, Any]:
        now = time.time()

        with self.lock:
            rates: dict[str, float] = {}
            for msgtype, stamps in self.rtcm_times.items():
                recent = [t for t in stamps if now - t <= 30.0]
                if len(recent) < 2:
                    rates[msgtype] = 0.0
                else:
                    span = max(recent[-1] - recent[0], 1.0)
                    rates[msgtype] = round(
                        (len(recent) - 1) / span,
                        3,
                    )

            survey_cfg = config["receiver"]["survey"]
            ntrip_cfg = config["ntrip"]

            return {
                "uptime_s": round(now - self.started_at, 1),
                "receiver": {
                    "connected": self.receiver_connected,
                    "waiting": self.receiver_waiting,
                    "error": self.receiver_error,
                    "backend": self.receiver_backend,
                    "port": self.receiver_port,
                    "fix_type": self.fix_type,
                    "satellites": self.satellites,
                    "lat": self.lat,
                    "lon": self.lon,
                    "hacc_m": self.hacc_m,
                    "connect_count": self.receiver_connect_count,
                    "disconnect_count": self.receiver_disconnect_count,
                    "last_connected_at": self.last_receiver_connected_at,
                    "last_disconnected_at": self.last_receiver_disconnected_at,
                    "recovery_reason": self.last_recovery_reason,
                },
                "satellites_detail": list(self.satellite_detail),
                "satellites_detail_updated_at":
                    self.satellite_detail_updated_at,
                "survey": {
                    "active": self.survey_active,
                    "valid": self.survey_valid,
                    "duration_s": self.survey_duration_s,
                    "minimum_duration_s":
                        survey_cfg["minimum_duration_seconds"],
                    "accuracy_m": self.survey_accuracy_m,
                    "accuracy_limit_m":
                        survey_cfg["accuracy_limit_m"],
                    "started_at": self.survey_started_at,
                    "completed_at": self.survey_completed_at,
                },
                "base": {
                    "fresh_1005": self.fresh_1005,
                    "lat": self.base_lat,
                    "lon": self.base_lon,
                    "ellipsoid_height_m": self.base_height_m,
                    "station_id": self.station_id,
                    "updated_at": self.base_updated_at,
                },
                "rtcm": {
                    "counts": dict(self.rtcm_counts),
                    "rates_hz": rates,
                    "last_seen": dict(self.rtcm_last_seen),
                },
                "ntrip": {
                    "ready": self.stream_ready,
                    "port": ntrip_cfg["port"],
                    "mountpoint": ntrip_cfg["mountpoint"],
                    "clients": len(self.ntrip_clients),
                    "client_peers": list(self.ntrip_clients.values()),
                },
            }
