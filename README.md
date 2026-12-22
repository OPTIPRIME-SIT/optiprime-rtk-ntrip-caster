# RTK NTRIP Caster

A lightweight, survey-aware NTRIP caster that forwards **receiver-generated
RTCM unchanged**.

The software is designed to run on ordinary Python-capable hosts, not only
Raspberry Pi hardware. It can run on Linux SBCs, Linux PCs, macOS, or Windows.
The current receiver backend targets **u-blox ZED-F9P / compatible UBX
receivers**. The receiver layer is isolated so additional GNSS backends can
be added without rewriting the NTRIP or web stack.

> **Design principle:** the host never regenerates RTCM 1005. A fresh
> receiver-generated 1005 is required after a valid Survey-In before NTRIP
> clients are allowed to receive corrections.

## Why this exists

Many base-station stacks can regenerate RTCM reference-station messages from
coordinates stored in software. That is useful in some deployments, but for a
portable base it creates a failure mode: stale coordinates can survive after
the antenna is moved.

RTK Caster uses a conservative workflow:

```text
Host starts
   |
   +-- receiver absent --> keep web/NTRIP services alive, retry receiver
   |
   +-- receiver connected
          |
          +-- start fresh Survey-In
          |
          +-- wait for valid=1, active=0
          |
          +-- require a fresh receiver-generated RTCM 1005
          |
          +-- open the NTRIP safety gate
```

If the receiver disconnects, the base session is invalidated, active NTRIP
clients are dropped, and a completely fresh Survey-In is required after the
receiver reconnects.

## Features

- Host-platform-independent Python application
- Automatic USB/serial discovery using pyserial metadata
- Explicit serial-port support for Linux, macOS and Windows
- u-blox ZED-F9P Survey-In control
- Fresh-Survey-In gating
- Fresh RTCM 1005 gating
- Raw RTCM forwarding without recreating the frame
- NTRIP caster with Basic authentication
- Web dashboard
- CLI control
- Satellite C/N0 indicators from `UBX-NAV-SAT`
- Runtime interface discovery for Ethernet, Wi-Fi, Tailscale and other links
- Hot-plug and accidental USB-disconnect recovery
- Linux systemd installer
- No desktop environment required

## Supported hosts

The application itself does not depend on Raspberry Pi APIs or GPIO.

Typical hosts include:

- Raspberry Pi Zero 2 W / 3 / 4 / 5
- Orange Pi and other Linux SBCs
- NVIDIA Jetson
- x86/ARM Debian or Ubuntu computers
- macOS
- Windows 10/11

The host only needs Python 3.10+ and a serial connection to the receiver.

## Receiver support

### Implemented

- `ublox_f9p`
  - USB/UART serial
  - `UBX-NAV-PVT`
  - `UBX-NAV-SAT`
  - `UBX-NAV-SVIN`
  - Survey-In control
  - RTCM 1005/1074/1084/1094/1124/1230

### Architecture

Receiver-specific behavior lives in:

```text
src/rtkcaster/receivers/
```

The NTRIP, web, configuration and host-network layers do not depend on F9P
USB device paths. Additional backends can implement the `ReceiverBackend`
interface.

## Quick start

### Linux / macOS

```bash
git clone https://github.com/OPTIPRIME-SIT/optiprime-rtk-ntrip-caster
cd optiprime-rtk-ntrip-caster

python3 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -e .

rtkcaster init
rtkcaster devices
rtkcaster serve --config config.json
```

### Windows PowerShell

```powershell
git clone https://github.com/OPTIPRIME-SIT/optiprime-rtk-ntrip-caster
cd optiprime-rtk-ntrip-caster

py -m venv .venv
.\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -e .

rtkcaster init
rtkcaster devices
rtkcaster serve --config config.json
```

`rtkcaster init` generates random web and NTRIP passwords and writes
`config.json`. On POSIX systems it also restricts the file to the current
user.

Open:

```text
http://<host>:8080
```

NTRIP defaults to:

```text
Host:       <host IPv4>
Port:       2101
Mountpoint: RTKBASE
Username:   shown in config/dashboard
Password:   shown in config/dashboard
```

The dashboard dynamically lists all usable IPv4 host interfaces rather than
assuming names such as `eth0` or `tailscale0`.

## Useful CLI commands

```bash
rtkcaster devices
rtkcaster interfaces

rtkcaster status --config config.json

rtkcaster survey-start \
  --config config.json \
  --duration 300 \
  --accuracy 2.0

rtkcaster survey-stop --config config.json
```

## Automatic startup on Linux

After testing manually:

```bash
./scripts/install-systemd.sh
```

The installer detects the current user and repository path. The systemd
service is intentionally **not tied to a USB device unit**. It starts even if
the receiver is absent, allowing the web UI and retry loop to remain alive
until the GNSS receiver is connected.

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Hot-plug safety

If the receiver is absent at host boot:

- web UI still starts;
- NTRIP listener still starts;
- correction stream remains blocked;
- receiver discovery retries automatically;
- connecting the receiver later starts a fresh Survey-In.

If the receiver is accidentally unplugged:

- the current base session is invalidated;
- the NTRIP gate closes;
- connected NTRIP clients are dropped;
- cached reference coordinates are cleared;
- reconnection triggers a fresh Survey-In.

This is intentionally conservative.

## Accuracy warning

Survey-In completion criteria are **not a guarantee of centimetre-level
absolute base coordinates**.

A rover may obtain centimetre-level *relative* precision while inheriting an
absolute offset from the base reference position. For high absolute accuracy,
configure a properly established fixed reference position instead of relying
on a short standalone Survey-In.

Fixed-position mode is planned but is not yet implemented in this release.

## Security

The built-in web and NTRIP servers use Basic authentication. Basic Auth does
not encrypt traffic.

Recommended deployment:

- Tailscale / WireGuard / trusted private network, or
- an HTTPS reverse proxy for the web interface.

Do not expose the management interface directly to the public internet.

See [SECURITY.md](SECURITY.md) and
[docs/SECURITY.md](docs/SECURITY.md).

## Project status

This is an early project. Test it with your receiver and rover before relying
on it for autonomous navigation or safety-critical positioning.

## Development

```bash
python -m pip install -e ".[dev]"
pytest
ruff check .
```

## License

MIT
