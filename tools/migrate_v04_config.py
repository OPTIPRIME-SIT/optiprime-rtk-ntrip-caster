#!/usr/bin/env python3
"""Convert the original flat RTKPi v0.4 JSON configuration to v0.5."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("old_config")
    parser.add_argument(
        "--output",
        default="config.migrated.json",
    )
    args = parser.parse_args()

    old = json.loads(
        Path(args.old_config).read_text(encoding="utf-8")
    )

    new = {
        "receiver": {
            "backend": "ublox_f9p",
            "port": old.get("serial_port", "auto"),
            "baudrate": old.get("serial_baud", 38400),
            "usb_vid": "1546",
            "usb_pid": "01A9",
            "usb_serial_number": None,
            "retry_seconds": old.get("receiver_retry_s", 2.0),
            "stale_seconds": old.get("receiver_stale_s", 5.0),
            "auto_start_survey":
                old.get("auto_start_survey", True),
            "survey": {
                "minimum_duration_seconds":
                    old.get("survey_duration_s", 300),
                "accuracy_limit_m":
                    old.get("survey_accuracy_m", 2.0),
            },
            "rtcm": old.get("rtcm", {}),
        },
        "ntrip": {
            "bind": old.get("ntrip_bind", "0.0.0.0"),
            "port": old.get("ntrip_port", 2101),
            "mountpoint": old.get("mountpoint", "RTKBASE"),
            "username":
                old.get("ntrip_username", "CHANGE_ME"),
            "password":
                old.get("ntrip_password", "CHANGE_ME"),
        },
        "web": {
            "bind": old.get("web_bind", "0.0.0.0"),
            "port": old.get("web_port", 8080),
            "username":
                old.get("admin_username", "admin"),
            "password":
                old.get("admin_password", "CHANGE_ME"),
            "allow_ntrip_credential_reveal": True,
        },
    }

    Path(args.output).write_text(
        json.dumps(new, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
