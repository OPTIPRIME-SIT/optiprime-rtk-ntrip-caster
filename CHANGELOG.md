# Changelog

## 0.5.0

- Refactored into an installable Python package.
- Removed Raspberry-Pi-specific host assumptions.
- Replaced Linux-only interface lookup with cross-platform `psutil`.
- Added automatic serial discovery through pyserial USB metadata.
- Added receiver-backend abstraction.
- Preserved u-blox ZED-F9P Survey-In and direct RTCM behavior.
- Added generated random credentials through `rtkcaster init`.
- Added Linux systemd installer.
- Added tests and GitHub Actions CI.
