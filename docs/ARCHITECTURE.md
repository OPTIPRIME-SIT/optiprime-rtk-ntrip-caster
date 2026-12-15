# Architecture

RTK Caster separates receiver-specific GNSS behavior from the host-facing
services.

```text
                    GNSS receiver
                         |
                   serial / USB / UART
                         |
                Receiver backend plugin
                         |
        +----------------+----------------+
        |                                 |
  status / control                  raw RTCM bytes
        |                                 |
    shared state                    safety gate
        |                                 |
   +----+-----+                      NTRIP caster
   |          |                            |
 Web API     CLI                       NTRIP clients
```

## Safety gate

For the `ublox_f9p` backend the NTRIP stream is considered safe only when:

1. the current `UBX-NAV-SVIN` state is `valid=1, active=0`; and
2. a fresh RTCM 1005 is decoded from the receiver after that survey.

The raw 1005 frame is then forwarded; it is not reconstructed.

## Receiver loss

Receiver loss closes the safety gate and clears trusted reference state.
Existing NTRIP clients are disconnected.

## Why the host network layer is generic

Interface addresses are discovered with `psutil`, not Linux-specific ioctl
calls. This permits the same web UI to display Ethernet, Wi-Fi, Tailscale or
other IPv4 links on Linux, macOS and Windows.
