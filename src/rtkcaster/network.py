from __future__ import annotations

import ipaddress
import socket
from typing import Iterable

import psutil


def classify_interface(name: str, address: str) -> str:
    lower = name.lower()

    if "tailscale" in lower:
        return "tailscale"

    if (
        lower.startswith(("eth", "enp", "eno", "ens", "enx"))
        or "ethernet" in lower
        or "lan" == lower
    ):
        return "ethernet"

    if (
        lower.startswith(("wl", "wlan"))
        or "wi-fi" in lower
        or "wifi" in lower
        or "wireless" in lower
    ):
        return "wifi"

    # Interface names vary by OS. This is a display hint only.
    try:
        ip = ipaddress.ip_address(address)
        if ip in ipaddress.ip_network("100.64.0.0/10"):
            return "overlay"
    except ValueError:
        pass

    return "other"


def list_ipv4_interfaces() -> list[dict[str, str]]:
    interfaces: list[dict[str, str]] = []

    for name, addrs in psutil.net_if_addrs().items():
        for addr in addrs:
            if addr.family != socket.AF_INET:
                continue

            address = addr.address
            if address.startswith("127."):
                continue

            interfaces.append({
                "name": name,
                "address": address,
                "kind": classify_interface(name, address),
            })

    kind_rank = {
        "tailscale": 0,
        "ethernet": 1,
        "wifi": 2,
        "overlay": 3,
        "other": 4,
    }

    return sorted(
        interfaces,
        key=lambda item: (
            kind_rank.get(item["kind"], 99),
            item["name"].lower(),
            item["address"],
        ),
    )
