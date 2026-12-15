#!/usr/bin/env bash
set -euo pipefail

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "This installer is for Linux/systemd hosts."
  exit 1
fi

if [[ "${EUID}" -eq 0 ]]; then
  if [[ -n "${SUDO_USER:-}" && "${SUDO_USER}" != "root" ]]; then
    APP_USER="${SUDO_USER}"
  else
    echo "Run this script as the normal user that owns the repository."
    exit 1
  fi
else
  APP_USER="${USER}"
fi

APP_HOME="$(getent passwd "${APP_USER}" | cut -d: -f6)"
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG_PATH="${APP_DIR}/config.json"
EXECUTABLE="${APP_DIR}/.venv/bin/rtkcaster"

if [[ ! -x "${EXECUTABLE}" ]]; then
  echo "Missing ${EXECUTABLE}"
  echo "Create .venv and run: python -m pip install -e ."
  exit 1
fi

if [[ ! -f "${CONFIG_PATH}" ]]; then
  echo "Missing ${CONFIG_PATH}"
  echo "Run: rtkcaster init --config ${CONFIG_PATH}"
  exit 1
fi

TMP="$(mktemp)"
trap 'rm -f "${TMP}"' EXIT

cat > "${TMP}" <<EOF
[Unit]
Description=Survey-aware RTK NTRIP caster
After=network.target
Wants=network.target
StartLimitIntervalSec=0

[Service]
Type=simple
User=${APP_USER}
Group=${APP_USER}
SupplementaryGroups=dialout
WorkingDirectory=${APP_DIR}
ExecStart=${EXECUTABLE} serve --config ${CONFIG_PATH}
Restart=always
RestartSec=3
TimeoutStopSec=10
KillSignal=SIGTERM
Environment=PYTHONUNBUFFERED=1
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full

[Install]
WantedBy=multi-user.target
EOF

sudo install -m 0644 "${TMP}" /etc/systemd/system/rtkcaster.service
sudo systemctl daemon-reload
sudo systemctl enable --now rtkcaster.service

echo
echo "Installed rtkcaster.service"
sudo systemctl status rtkcaster.service --no-pager || true
echo
echo "Logs:"
echo "  journalctl -u rtkcaster -f"
