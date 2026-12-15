from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__
from .auth import basic_auth_header
from .config import (
    generated_config,
    load_config,
    write_config,
)
from .network import list_ipv4_interfaces


def _api_request(config, method, path, body=None):
    web = config["web"]
    host = "127.0.0.1"
    url = f"http://{host}:{web['port']}{path}"

    headers = {
        "Authorization": basic_auth_header(
            web["username"],
            web["password"],
        ),
        "Content-Type": "application/json",
    }

    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")

    request = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method=method,
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=15,
        ) as response:
            return json.loads(
                response.read().decode("utf-8")
            )
    except urllib.error.HTTPError as exc:
        text = exc.read().decode(
            "utf-8",
            errors="replace",
        )
        raise RuntimeError(
            f"HTTP {exc.code}: {text}"
        ) from exc


def cmd_init(args):
    config = generated_config()
    write_config(
        Path(args.config).expanduser(),
        config,
        overwrite=args.force,
    )

    print(f"Created {Path(args.config).expanduser()}")
    print("Random web and NTRIP passwords were generated.")
    print("Review the config before starting the service.")


def cmd_devices(args):
    try:
        from serial.tools import list_ports
    except ImportError:
        raise SystemExit(
            "pyserial is not installed. "
            "Install the project dependencies first."
        )

    ports = list(list_ports.comports())

    if not ports:
        print("No serial devices found.")
        return

    for item in ports:
        vid = f"{item.vid:04X}" if item.vid is not None else "-"
        pid = f"{item.pid:04X}" if item.pid is not None else "-"

        print(
            f"{item.device}\n"
            f"  description: {item.description}\n"
            f"  VID:PID:     {vid}:{pid}\n"
            f"  serial:      {item.serial_number or '-'}\n"
        )


def cmd_interfaces(args):
    items = list_ipv4_interfaces()

    if not items:
        print("No non-loopback IPv4 interfaces found.")
        return

    for item in items:
        print(
            f"{item['kind']:10} "
            f"{item['name']:20} "
            f"{item['address']}"
        )


def cmd_serve(args):
    from .app import CasterApplication

    config = load_config(
        Path(args.config).expanduser()
    )

    logging.basicConfig(
        level=getattr(
            logging,
            args.log_level.upper(),
            logging.INFO,
        ),
        format=(
            "%(asctime)s %(levelname)s %(message)s"
        ),
    )

    app = CasterApplication(config)

    try:
        asyncio.run(app.run_until_stopped())
    except KeyboardInterrupt:
        pass


def cmd_status(args):
    config = load_config(
        Path(args.config).expanduser()
    )
    status = _api_request(
        config,
        "GET",
        "/api/status",
    )
    print(json.dumps(status, indent=2))


def cmd_survey_start(args):
    config = load_config(
        Path(args.config).expanduser()
    )

    body = {}
    if args.duration is not None:
        body["minimum_duration_seconds"] = args.duration
    if args.accuracy is not None:
        body["accuracy_limit_m"] = args.accuracy

    result = _api_request(
        config,
        "POST",
        "/api/survey/start",
        body,
    )
    print(json.dumps(result, indent=2))


def cmd_survey_stop(args):
    config = load_config(
        Path(args.config).expanduser()
    )

    result = _api_request(
        config,
        "POST",
        "/api/survey/stop",
        {},
    )
    print(json.dumps(result, indent=2))


def build_parser():
    parser = argparse.ArgumentParser(
        prog="rtkcaster",
        description=(
            "Survey-aware direct-RTCM NTRIP caster"
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=__version__,
    )

    sub = parser.add_subparsers(
        dest="command",
        required=True,
    )

    p_init = sub.add_parser(
        "init",
        help="Create a config with random credentials",
    )
    p_init.add_argument(
        "--config",
        default="config.json",
    )
    p_init.add_argument(
        "--force",
        action="store_true",
    )
    p_init.set_defaults(func=cmd_init)

    p_devices = sub.add_parser(
        "devices",
        help="List serial devices",
    )
    p_devices.set_defaults(func=cmd_devices)

    p_interfaces = sub.add_parser(
        "interfaces",
        help="List usable host IPv4 interfaces",
    )
    p_interfaces.set_defaults(func=cmd_interfaces)

    p_serve = sub.add_parser(
        "serve",
        help="Run the caster daemon",
    )
    p_serve.add_argument(
        "--config",
        default="config.json",
    )
    p_serve.add_argument(
        "--log-level",
        default="INFO",
    )
    p_serve.set_defaults(func=cmd_serve)

    p_status = sub.add_parser("status")
    p_status.add_argument(
        "--config",
        default="config.json",
    )
    p_status.set_defaults(func=cmd_status)

    p_start = sub.add_parser(
        "survey-start",
        help="Start a fresh receiver Survey-In",
    )
    p_start.add_argument(
        "--config",
        default="config.json",
    )
    p_start.add_argument(
        "--duration",
        type=int,
    )
    p_start.add_argument(
        "--accuracy",
        type=float,
    )
    p_start.set_defaults(func=cmd_survey_start)

    p_stop = sub.add_parser(
        "survey-stop",
        help="Disable receiver timing mode",
    )
    p_stop.add_argument(
        "--config",
        default="config.json",
    )
    p_stop.set_defaults(func=cmd_survey_stop)

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    try:
        args.func(args)
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
