from __future__ import annotations

import asyncio
import concurrent.futures
import logging
import queue
import threading
import time
from typing import Any

import serial
from serial.tools import list_ports
from pyubx2 import (
    RTCM3_PROTOCOL,
    UBXMessage,
    UBXReader,
    ecef2llh,
    protocol,
)

from .base import ReceiverBackend


def _hex_int(value: str | int | None) -> int | None:
    if value is None:
        return None
    if isinstance(value, int):
        return value
    return int(value, 16)


def discover_serial_port(receiver_cfg: dict[str, Any]) -> str:
    """
    Resolve the configured serial port.

    port may be an explicit host-specific device:
      Linux:  /dev/ttyACM0
      macOS:  /dev/cu.usbmodemXXXX
      Windows: COM5

    Or "auto", in which case pyserial USB metadata is used.
    """
    configured = str(receiver_cfg.get("port", "auto"))
    if configured.lower() != "auto":
        return configured

    wanted_vid = _hex_int(receiver_cfg.get("usb_vid"))
    wanted_pid = _hex_int(receiver_cfg.get("usb_pid"))
    wanted_serial = receiver_cfg.get("usb_serial_number")

    matches = []

    for item in list_ports.comports():
        if wanted_vid is not None and item.vid != wanted_vid:
            continue
        if wanted_pid is not None and item.pid != wanted_pid:
            continue
        if (
            wanted_serial
            and item.serial_number != wanted_serial
        ):
            continue

        matches.append(item)

    if not matches:
        raise FileNotFoundError(
            "No matching receiver found. "
            "Use `rtkcaster devices` or set receiver.port explicitly."
        )

    if len(matches) > 1 and not wanted_serial:
        choices = ", ".join(item.device for item in matches)
        raise RuntimeError(
            "Multiple matching receivers found: "
            f"{choices}. Configure receiver.port or usb_serial_number."
        )

    return matches[0].device


class UbloxF9PBackend(threading.Thread, ReceiverBackend):
    """u-blox ZED-F9P Survey-In + direct-RTCM backend."""

    name = "ublox_f9p"

    def __init__(
        self,
        config,
        state,
        loop,
        broadcast_queue,
        client_control_queue,
    ):
        super().__init__(name="ublox-f9p", daemon=True)

        self.config = config
        self.receiver_cfg = config["receiver"]
        self.state = state
        self.loop = loop
        self.broadcast_queue = broadcast_queue
        self.client_control_queue = client_control_queue

        self.commands: queue.Queue = queue.Queue()
        self.stop_event = threading.Event()

        self.stream = None
        self.reader = None
        self.current_port = None
        self.last_rx_monotonic = None

    def submit(self, command: str, **kwargs):
        future = concurrent.futures.Future()
        self.commands.put((command, kwargs, future))
        return future

    def stop(self) -> None:
        self.stop_event.set()

    def _signal_client_drop(self, reason: str) -> None:
        def enqueue():
            try:
                self.client_control_queue.put_nowait({
                    "action": "drop_clients",
                    "reason": reason,
                })
            except asyncio.QueueFull:
                pass

        self.loop.call_soon_threadsafe(enqueue)

    def _broadcast(self, raw: bytes) -> None:
        def enqueue():
            try:
                self.broadcast_queue.put_nowait(raw)
            except asyncio.QueueFull:
                try:
                    self.broadcast_queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass

                try:
                    self.broadcast_queue.put_nowait(raw)
                except asyncio.QueueFull:
                    pass

        self.loop.call_soon_threadsafe(enqueue)

    def _wait_ack(self, timeout: float = 5.0) -> None:
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            raw, msg = self.reader.read()

            if msg is None:
                continue

            self.last_rx_monotonic = time.monotonic()

            if msg.identity == "ACK-ACK":
                return

            if msg.identity == "ACK-NAK":
                raise RuntimeError(
                    "F9P rejected CFG-VALSET"
                )

            self._handle_message(raw, msg)

        raise TimeoutError("No ACK received from F9P")

    def _send_config(self, settings) -> None:
        # RAM-only. Reapplied on every receiver connection/reconnection.
        msg = UBXMessage.config_set(1, 0, settings)
        self.stream.write(msg.serialize())
        self.stream.flush()
        self._wait_ack()

    def _start_survey(
        self,
        duration_seconds: int,
        accuracy_limit_m: float,
    ) -> None:
        if duration_seconds < 1:
            raise ValueError("duration must be >= 1 second")
        if accuracy_limit_m <= 0:
            raise ValueError("accuracy must be > 0 metres")

        logging.info(
            "Fresh Survey-In requested: %ss %.3fm",
            duration_seconds,
            accuracy_limit_m,
        )

        self._signal_client_drop("Fresh Survey-In started")
        self.state.reset_for_new_survey()

        # Explicitly leave any previous Survey-In/fixed timing mode.
        self._send_config([("CFG_TMODE_MODE", 0)])
        time.sleep(0.5)
        self.stream.reset_input_buffer()

        accuracy_cfg = int(round(accuracy_limit_m * 10000.0))
        rtcm = self.receiver_cfg["rtcm"]

        settings = [
            ("CFG_USBOUTPROT_UBX", 1),
            ("CFG_USBOUTPROT_RTCM3X", 1),

            ("CFG_MSGOUT_UBX_NAV_PVT_USB", 1),
            ("CFG_MSGOUT_UBX_NAV_SVIN_USB", 1),
            ("CFG_MSGOUT_UBX_NAV_SAT_USB", 1),

            ("CFG_TMODE_MODE", 1),
            (
                "CFG_TMODE_SVIN_MIN_DUR",
                int(duration_seconds),
            ),
            (
                "CFG_TMODE_SVIN_ACC_LIMIT",
                accuracy_cfg,
            ),

            (
                "CFG_MSGOUT_RTCM_3X_TYPE1005_USB",
                int(rtcm["1005_interval_epochs"]),
            ),
            (
                "CFG_MSGOUT_RTCM_3X_TYPE1074_USB",
                int(rtcm["1074_interval_epochs"]),
            ),
            (
                "CFG_MSGOUT_RTCM_3X_TYPE1084_USB",
                int(rtcm["1084_interval_epochs"]),
            ),
            (
                "CFG_MSGOUT_RTCM_3X_TYPE1094_USB",
                int(rtcm["1094_interval_epochs"]),
            ),
            (
                "CFG_MSGOUT_RTCM_3X_TYPE1124_USB",
                int(rtcm["1124_interval_epochs"]),
            ),
            (
                "CFG_MSGOUT_RTCM_3X_TYPE1230_USB",
                int(rtcm["1230_interval_epochs"]),
            ),
        ]

        self._send_config(settings)
        logging.info("F9P acknowledged Survey-In configuration")

    def _stop_survey(self) -> None:
        self._signal_client_drop("Survey-In stopped")

        with self.state.lock:
            self.state.stream_ready = False
            self.state.fresh_1005 = False

        self._send_config([("CFG_TMODE_MODE", 0)])
        logging.info("Survey-In disabled")

    def _handle_command(self, item) -> None:
        command, kwargs, future = item

        try:
            if command == "start_survey":
                self._start_survey(
                    int(kwargs["duration_seconds"]),
                    float(kwargs["accuracy_limit_m"]),
                )
                future.set_result({"ok": True})

            elif command == "stop_survey":
                self._stop_survey()
                future.set_result({"ok": True})

            else:
                raise ValueError(
                    f"Unknown receiver command: {command}"
                )

        except Exception as exc:
            future.set_exception(exc)

    @staticmethod
    def _clean_pvt(msg):
        fix_type = int(msg.fixType)
        satellites = int(msg.numSV)

        raw_hacc = int(msg.hAcc)
        hacc_m = float(raw_hacc) / 1000.0

        if (
            raw_hacc >= 0xFFFFFF00
            or hacc_m < 0
            or hacc_m > 100000
        ):
            hacc_m = None

        lat = float(msg.lat)
        lon = float(msg.lon)

        if fix_type == 0:
            lat = None
            lon = None

        return fix_type, satellites, lat, lon, hacc_m

    @staticmethod
    def _parse_nav_sat(msg):
        result = []
        count = int(getattr(msg, "numSvs", 0))

        constellation_id = {
            0: "GPS",
            1: "SBAS",
            2: "GAL",
            3: "BDS",
            4: "IMES",
            5: "QZSS",
            6: "GLO",
        }

        for index in range(1, count + 1):
            suffix = f"_{index:02d}"

            gnss_raw = getattr(
                msg,
                f"gnssId{suffix}",
                None,
            )

            if isinstance(gnss_raw, int):
                gnss = constellation_id.get(
                    gnss_raw,
                    str(gnss_raw),
                )
            else:
                gnss = str(gnss_raw)

            result.append({
                "gnss": gnss,
                "sv_id": getattr(
                    msg,
                    f"svId{suffix}",
                    None,
                ),
                "cno": getattr(
                    msg,
                    f"cno{suffix}",
                    None,
                ),
                "elevation_deg": getattr(
                    msg,
                    f"elev{suffix}",
                    None,
                ),
                "azimuth_deg": getattr(
                    msg,
                    f"azim{suffix}",
                    None,
                ),
                "used": bool(
                    getattr(
                        msg,
                        f"svUsed{suffix}",
                        0,
                    )
                ),
            })

        result.sort(
            key=lambda sat: (
                not sat["used"],
                -(sat["cno"] or 0),
                sat["gnss"],
                sat["sv_id"] or 0,
            )
        )

        return result

    def _handle_message(self, raw, msg) -> None:
        identity = getattr(msg, "identity", None)
        now = time.time()

        if identity == "NAV-PVT":
            (
                fix_type,
                satellites,
                lat,
                lon,
                hacc_m,
            ) = self._clean_pvt(msg)

            with self.state.lock:
                self.state.fix_type = fix_type
                self.state.satellites = satellites
                self.state.lat = lat
                self.state.lon = lon
                self.state.hacc_m = hacc_m

            return

        if identity == "NAV-SAT":
            satellites = self._parse_nav_sat(msg)

            with self.state.lock:
                self.state.satellite_detail = satellites
                self.state.satellite_detail_updated_at = now

            return

        if identity == "NAV-SVIN":
            active = bool(msg.active)
            valid = bool(msg.valid)

            raw_accuracy = int(msg.meanAcc)
            accuracy_m = float(raw_accuracy) / 10000.0

            if (
                raw_accuracy >= 0xFFFFFF00
                or accuracy_m < 0
                or accuracy_m > 100000
            ):
                accuracy_m = None

            drop_clients = False

            with self.state.lock:
                if active:
                    drop_clients = self.state.stream_ready
                    self.state.stream_ready = False
                    self.state.fresh_1005 = False

                self.state.survey_active = active
                self.state.survey_valid = valid
                self.state.survey_duration_s = int(msg.dur)
                self.state.survey_accuracy_m = accuracy_m

                if (
                    valid
                    and not active
                    and self.state.survey_completed_at is None
                ):
                    self.state.survey_completed_at = now
                    logging.info(
                        "Survey-In COMPLETE: duration=%ss accuracy=%s",
                        self.state.survey_duration_s,
                        (
                            f"{accuracy_m:.3f}m"
                            if accuracy_m is not None
                            else "unknown"
                        ),
                    )

            if drop_clients:
                self._signal_client_drop(
                    "Receiver entered Survey-In"
                )

            return

        if raw and protocol(raw) == RTCM3_PROTOCOL:
            msgtype = str(identity)

            with self.state.lock:
                self.state.rtcm_counts[msgtype] += 1
                self.state.rtcm_last_seen[msgtype] = now
                self.state.rtcm_times[msgtype].append(now)

                survey_ok = (
                    self.state.survey_valid
                    and not self.state.survey_active
                )

            # This is the critical safety gate:
            # the 1005 must have come from the receiver after THIS survey.
            if msgtype == "1005" and survey_ok:
                try:
                    lat, lon, height = ecef2llh(
                        msg.DF025,
                        msg.DF026,
                        msg.DF027,
                    )
                    station_id = int(msg.DF003)
                except Exception:
                    logging.exception(
                        "Failed to decode receiver RTCM 1005"
                    )
                    return

                with self.state.lock:
                    self.state.base_lat = float(lat)
                    self.state.base_lon = float(lon)
                    self.state.base_height_m = float(height)
                    self.state.station_id = station_id
                    self.state.base_updated_at = now
                    self.state.fresh_1005 = True
                    self.state.stream_ready = True

                logging.info(
                    "Fresh receiver RTCM 1005 accepted: "
                    "%.10f %.10f %.4fm station=%s",
                    lat,
                    lon,
                    height,
                    station_id,
                )

            with self.state.lock:
                ready = self.state.stream_ready

            # Forward the exact raw RTCM frame. No regeneration.
            if ready:
                self._broadcast(raw)

    def _open_receiver(self) -> None:
        port = discover_serial_port(self.receiver_cfg)
        baudrate = int(self.receiver_cfg["baudrate"])

        self.stream = serial.Serial(
            port,
            baudrate,
            timeout=0.25,
        )
        self.reader = UBXReader(self.stream)
        self.current_port = port
        self.last_rx_monotonic = time.monotonic()

        self.state.mark_receiver_connected(
            backend=self.name,
            port=port,
        )

        logging.info(
            "Opened F9P %s @ %s",
            port,
            baudrate,
        )

    def run(self) -> None:
        while not self.stop_event.is_set():
            try:
                self._open_receiver()

                if self.receiver_cfg.get(
                    "auto_start_survey",
                    True,
                ):
                    survey = self.receiver_cfg["survey"]
                    self._start_survey(
                        int(
                            survey[
                                "minimum_duration_seconds"
                            ]
                        ),
                        float(
                            survey["accuracy_limit_m"]
                        ),
                    )

                while not self.stop_event.is_set():
                    try:
                        command = self.commands.get_nowait()
                    except queue.Empty:
                        command = None

                    if command is not None:
                        self._handle_command(command)
                        continue

                    raw, msg = self.reader.read()

                    if msg is not None:
                        self.last_rx_monotonic = time.monotonic()
                        self._handle_message(raw, msg)

                    elif (
                        self.last_rx_monotonic is not None
                        and (
                            time.monotonic()
                            - self.last_rx_monotonic
                        )
                        > float(
                            self.receiver_cfg["stale_seconds"]
                        )
                    ):
                        raise serial.SerialException(
                            "Receiver stream stalled for >"
                            f"{self.receiver_cfg['stale_seconds']}s"
                        )

            except (
                serial.SerialException,
                OSError,
                RuntimeError,
            ) as exc:
                logging.warning("Receiver unavailable: %s", exc)
                self.state.mark_receiver_lost(str(exc))
                self._signal_client_drop(
                    "Receiver disconnected or unavailable"
                )
                self.stop_event.wait(
                    float(self.receiver_cfg["retry_seconds"])
                )

            except Exception as exc:
                logging.exception("Receiver backend error")
                self.state.mark_receiver_lost(str(exc))
                self._signal_client_drop(
                    "Receiver backend error"
                )
                self.stop_event.wait(
                    float(self.receiver_cfg["retry_seconds"])
                )

            finally:
                if self.stream is not None:
                    try:
                        self.stream.close()
                    except Exception:
                        pass

                self.stream = None
                self.reader = None
                self.current_port = None
