# Deployment

## Linux

The application can run interactively:

```bash
rtkcaster serve --config config.json
```

For unattended operation:

```bash
./scripts/install-systemd.sh
```

The service starts even when the GNSS receiver is absent.

### Serial permissions

Many Linux distributions assign serial devices to the `dialout` group.

Check:

```bash
groups
```

If required:

```bash
sudo usermod -aG dialout "$USER"
```

Log out and back in afterward.

## macOS

Run the application from a virtual environment or another Python
installation:

```bash
rtkcaster devices
rtkcaster serve --config config.json
```

Use the `/dev/cu.*` device reported by `rtkcaster devices`, or leave the port
on `auto` when USB VID/PID discovery works.

For long-running deployments, use `launchd` or another process supervisor.

## Windows

PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
rtkcaster devices
rtkcaster serve --config config.json
```

An explicit serial port can be set to `COM5`, `COM6`, etc.

For unattended startup, use Windows Task Scheduler or a Windows service
wrapper appropriate to your environment.

## Tailscale

Tailscale is optional. If installed, its IPv4 address automatically appears
in the dashboard along with Ethernet/Wi-Fi addresses.

The caster does not call Tailscale APIs and does not require Tailscale to
function.

## Firewall

If binding to `0.0.0.0`, restrict ports 8080 and 2101 to trusted networks.
