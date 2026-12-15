# Security notes

## Plaintext credentials

`config.json` contains credentials unless you use environment-variable
overrides. `rtkcaster init` restricts this file to the current user on POSIX
systems.

Do not commit `config.json`. It is included in `.gitignore`.

## HTTP Basic authentication

The web UI and NTRIP endpoint use Basic authentication. Authentication is
not encryption.

Use one of:

- Tailscale / WireGuard;
- a trusted private LAN;
- HTTPS termination with a reverse proxy.

Do not expose the management UI directly to the public internet.

## Credential reveal

The dashboard can reveal NTRIP credentials to an authenticated administrator
when `web.allow_ntrip_credential_reveal` is `true`.

Disable it if that behavior is inappropriate for your deployment.

## Receiver safety

A fresh survey and receiver-generated RTCM 1005 are required before the
NTRIP safety gate opens. A serial disconnect invalidates that state.

This protects against stale software-side reference coordinates, but it does
not detect every possible physical antenna movement while the receiver
remains connected.
