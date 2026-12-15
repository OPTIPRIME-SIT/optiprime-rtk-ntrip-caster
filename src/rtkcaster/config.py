from __future__ import annotations

import copy
import json
import os
import secrets
import stat
from pathlib import Path
from typing import Any

DEFAULT_CONFIG: dict[str, Any] = {
    "receiver": {
        "backend": "ublox_f9p",
        "port": "auto",
        "baudrate": 38400,
        "usb_vid": "1546",
        "usb_pid": "01A9",
        "usb_serial_number": None,
        "retry_seconds": 2.0,
        "stale_seconds": 5.0,
        "auto_start_survey": True,
        "survey": {
            "minimum_duration_seconds": 300,
            "accuracy_limit_m": 2.0,
        },
        "rtcm": {
            "1005_interval_epochs": 10,
            "1074_interval_epochs": 1,
            "1084_interval_epochs": 1,
            "1094_interval_epochs": 1,
            "1124_interval_epochs": 1,
            "1230_interval_epochs": 10,
        },
    },
    "ntrip": {
        "bind": "0.0.0.0",
        "port": 2101,
        "mountpoint": "RTKBASE",
        "username": "CHANGE_ME",
        "password": "CHANGE_ME",
    },
    "web": {
        "bind": "0.0.0.0",
        "port": 8080,
        "username": "admin",
        "password": "CHANGE_ME",
        "allow_ntrip_credential_reveal": True,
    },
}

ENV_OVERRIDES = {
    "RTKCASTER_NTRIP_USERNAME": ("ntrip", "username"),
    "RTKCASTER_NTRIP_PASSWORD": ("ntrip", "password"),
    "RTKCASTER_WEB_USERNAME": ("web", "username"),
    "RTKCASTER_WEB_PASSWORD": ("web", "password"),
}


def deep_merge(base: dict[str, Any], update: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in update.items():
        if (
            isinstance(value, dict)
            and isinstance(result.get(key), dict)
        ):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _apply_env_overrides(cfg: dict[str, Any]) -> None:
    for env_name, path in ENV_OVERRIDES.items():
        value = os.getenv(env_name)
        if value is None:
            continue
        target = cfg
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value


def validate_config(cfg: dict[str, Any]) -> None:
    receiver = cfg["receiver"]
    ntrip = cfg["ntrip"]
    web = cfg["web"]

    if receiver["backend"] not in {"ublox_f9p"}:
        raise ValueError(
            "Unsupported receiver backend. "
            "Currently implemented: ublox_f9p"
        )

    if int(receiver["baudrate"]) <= 0:
        raise ValueError("receiver.baudrate must be positive")

    if float(receiver["retry_seconds"]) <= 0:
        raise ValueError("receiver.retry_seconds must be positive")

    if float(receiver["stale_seconds"]) <= 0:
        raise ValueError("receiver.stale_seconds must be positive")

    survey = receiver["survey"]
    if int(survey["minimum_duration_seconds"]) < 1:
        raise ValueError(
            "receiver.survey.minimum_duration_seconds must be >= 1"
        )
    if float(survey["accuracy_limit_m"]) <= 0:
        raise ValueError(
            "receiver.survey.accuracy_limit_m must be > 0"
        )

    for section, name in ((ntrip, "ntrip"), (web, "web")):
        port = int(section["port"])
        if not 1 <= port <= 65535:
            raise ValueError(f"{name}.port must be 1..65535")

    if not str(ntrip["mountpoint"]).strip():
        raise ValueError("ntrip.mountpoint may not be empty")

    placeholders = {"CHANGE_ME", "change-me", ""}
    if ntrip["username"] in placeholders:
        raise ValueError(
            "Set ntrip.username (or RTKCASTER_NTRIP_USERNAME)"
        )
    if ntrip["password"] in placeholders:
        raise ValueError(
            "Set ntrip.password (or RTKCASTER_NTRIP_PASSWORD)"
        )
    if web["username"] in placeholders:
        raise ValueError(
            "Set web.username (or RTKCASTER_WEB_USERNAME)"
        )
    if web["password"] in placeholders:
        raise ValueError(
            "Set web.password (or RTKCASTER_WEB_PASSWORD)"
        )


def load_config(path: Path) -> dict[str, Any]:
    loaded = json.loads(path.read_text(encoding="utf-8"))
    cfg = deep_merge(DEFAULT_CONFIG, loaded)
    _apply_env_overrides(cfg)
    validate_config(cfg)
    return cfg


def generated_config() -> dict[str, Any]:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["ntrip"]["username"] = "rover"
    cfg["ntrip"]["password"] = secrets.token_urlsafe(18)
    cfg["web"]["password"] = secrets.token_urlsafe(18)
    return cfg


def write_config(
    path: Path,
    cfg: dict[str, Any],
    overwrite: bool = False,
) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(path)

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(cfg, indent=2) + "\n",
        encoding="utf-8",
    )

    # Restrict plaintext credentials on POSIX systems.
    if os.name == "posix":
        path.chmod(stat.S_IRUSR | stat.S_IWUSR)
