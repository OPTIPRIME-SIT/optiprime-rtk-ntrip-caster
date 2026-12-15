# Configuration

Configuration is JSON.

The recommended starting point is:

```bash
rtkcaster init
```

This creates `config.json` with random credentials.

## Receiver

```json
{
  "receiver": {
    "backend": "ublox_f9p",
    "port": "auto",
    "baudrate": 38400,
    "usb_vid": "1546",
    "usb_pid": "01A9",
    "usb_serial_number": null,
    "retry_seconds": 2.0,
    "stale_seconds": 5.0,
    "auto_start_survey": true,
    "survey": {
      "minimum_duration_seconds": 300,
      "accuracy_limit_m": 2.0
    }
  }
}
```

`port` can also be explicit:

- Linux: `/dev/ttyACM0`
- macOS: `/dev/cu.usbmodem...`
- Windows: `COM5`

With `port: "auto"` the u-blox USB VID/PID is matched using pyserial.

If multiple matching receivers are attached, configure an explicit port or
`usb_serial_number`.

## NTRIP

```json
{
  "ntrip": {
    "bind": "0.0.0.0",
    "port": 2101,
    "mountpoint": "RTKBASE",
    "username": "rover",
    "password": "..."
  }
}
```

## Web UI

```json
{
  "web": {
    "bind": "0.0.0.0",
    "port": 8080,
    "username": "admin",
    "password": "...",
    "allow_ntrip_credential_reveal": true
  }
}
```

Set `allow_ntrip_credential_reveal` to `false` if operators should not be
able to reveal NTRIP credentials from the dashboard.

## Environment-variable secret overrides

These override JSON values at runtime:

```text
RTKCASTER_NTRIP_USERNAME
RTKCASTER_NTRIP_PASSWORD
RTKCASTER_WEB_USERNAME
RTKCASTER_WEB_PASSWORD
```

This is useful when secrets are supplied by a service manager or container
environment.
