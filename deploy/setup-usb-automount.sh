#!/usr/bin/env bash
# Generic Linux / ARM Box USB Music Drive Auto-Remount Installer for MusicAlive
# Usage:
#   sudo bash deploy/setup-usb-automount.sh <DISK_UUID> <MOUNT_POINT> [CONTAINER_NAME]
# Example:
#   sudo bash deploy/setup-usb-automount.sh FFA6-7560 /mnt/ssd musicalive_app

set -euo pipefail

DISK_UUID="${1:-}"
MOUNT_POINT="${2:-/mnt/ssd}"
CONTAINER_NAME="${3:-musicalive}"

if [[ -z "${DISK_UUID}" ]]; then
  echo "Usage: sudo bash $0 <DISK_UUID> <MOUNT_POINT> [CONTAINER_NAME]"
  exit 1
fi

if [[ "${EUID}" -ne 0 ]]; then
  echo "Please run as root (sudo)."
  exit 1
fi

HELPER="/usr/local/bin/musicalive-usb-remount.sh"
cat > "${HELPER}" << EOF
#!/usr/bin/env bash
set -e
MOUNT_POINT="${MOUNT_POINT}"
CONTAINER_NAME="${CONTAINER_NAME}"

mkdir -p "\${MOUNT_POINT}"
if ! mountpoint -q "\${MOUNT_POINT}"; then
  mount "\${MOUNT_POINT}" || exit 0
fi

# Refresh container bind-mount view if container is running
if command -v docker >/dev/null 2>&1; then
  if docker ps --format '{{.Names}}' | grep -qx "\${CONTAINER_NAME}"; then
    docker restart "\${CONTAINER_NAME}" >/dev/null 2>&1 || true
  fi
fi
EOF
chmod +x "${HELPER}"

SERVICE="/etc/systemd/system/musicalive-usb-remount.service"
cat > "${SERVICE}" << EOF
[Unit]
Description=MusicAlive USB Music Drive Auto-Remount
After=local-fs.target docker.service

[Service]
Type=oneshot
ExecStart=${HELPER}
EOF

RULE="/etc/udev/rules.d/99-musicalive-usb-remount.rules"
cat > "${RULE}" << EOF
ACTION=="add", SUBSYSTEM=="block", ENV{ID_FS_UUID}=="${DISK_UUID}", TAG+="systemd", ENV{SYSTEMD_WANTS}="musicalive-usb-remount.service"
EOF

systemctl daemon-reload
udevadm control --reload-rules

# Run once right now to mount immediately if disk is already plugged in
"${HELPER}"
echo "Done! USB drive UUID=${DISK_UUID} will now auto-remount to ${MOUNT_POINT} on hotplug."
