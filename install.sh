#!/usr/bin/env bash
set -euo pipefail

# Automated VPS installer for record-stream (Ubuntu/Debian + systemd).
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/RigenEdnu/record-stream/main/install.sh | sudo bash
# Optional env overrides:
#   INSTALL_DIR=/opt/record-stream BRANCH=main PORT=8000 APP_PIN=123456 HOST=0.0.0.0

REPO_URL="${REPO_URL:-https://github.com/RigenEdnu/record-stream.git}"
BRANCH="${BRANCH:-main}"
INSTALL_DIR="${INSTALL_DIR:-/opt/record-stream}"
SERVICE_NAME="${SERVICE_NAME:-record-stream}"
APP_USER_SYS="${APP_USER_SYS:-recordstream}"
HOST="${HOST:-}"
PORT="${PORT:-8000}"
CHECK_INTERVAL="${CHECK_INTERVAL:-45}"
MIN_FREE_DISK_GB="${MIN_FREE_DISK_GB:-0.5}"
APP_PIN="${APP_PIN:-}"
COOKIE_SECURE="${COOKIE_SECURE:-false}"
ENABLE_API_DOCS="${ENABLE_API_DOCS:-false}"
IA_ACCESS_KEY="${IA_ACCESS_KEY:-}"
IA_SECRET_KEY="${IA_SECRET_KEY:-}"
IA_IDENTIFIER_PREFIX="${IA_IDENTIFIER_PREFIX:-}"
IA_COLLECTION="${IA_COLLECTION:-}"
IA_DELETE_AFTER_UPLOAD="${IA_DELETE_AFTER_UPLOAD:-false}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Harap jalankan sebagai root (sudo bash install.sh)." >&2
  exit 1
fi

# Secure default: require APP_PIN or keep service bound to loopback unless caller explicitly overrides HOST
if [[ -z "${APP_PIN}" ]]; then
  if [[ -z "${HOST}" ]]; then
    HOST="127.0.0.1"
    echo "PERINGATAN: APP_PIN kosong, HOST diset ke 127.0.0.1 (lokal/reverse proxy saja)."
  else
    echo "Error: APP_PIN wajib diisi jika HOST di-override ke '${HOST}'." >&2
    exit 1
  fi
elif [[ -z "${HOST}" ]]; then
  HOST="0.0.0.0"
fi

echo "[1/6] Memeriksa paket sistem..."
if command -v apt-get >/dev/null 2>&1; then
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -y
  apt-get install -y --no-install-recommends \
    git curl ca-certificates ffmpeg python3 python3-venv python3-pip
else
  echo "Error: hanya mendukung Debian/Ubuntu (apt-get tidak ditemukan)." >&2
  exit 1
fi

PY_VER="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)'; then
  echo "Error: butuh Python >= 3.11 (terdeteksi ${PY_VER})." >&2
  exit 1
fi

echo "[2/6] Menyiapkan user sistem ${APP_USER_SYS}..."
if ! id -u "${APP_USER_SYS}" >/dev/null 2>&1; then
  useradd --system --no-create-home --home-dir "${INSTALL_DIR}" --shell /usr/sbin/nologin "${APP_USER_SYS}"
fi

echo "[3/6] Clone / update repo ${REPO_URL} (${BRANCH})..."
if [[ -d "${INSTALL_DIR}/.git" ]]; then
  git -C "${INSTALL_DIR}" fetch origin "${BRANCH}"
  git -C "${INSTALL_DIR}" checkout "${BRANCH}"
  git -C "${INSTALL_DIR}" pull --ff-only origin "${BRANCH}"
else
  mkdir -p "${INSTALL_DIR}"
  git clone --branch "${BRANCH}" --depth 1 "${REPO_URL}" "${INSTALL_DIR}"
fi

mkdir -p "${INSTALL_DIR}/data" "${INSTALL_DIR}/recordings"

echo "[4/6] Menyiapkan virtualenv & dependensi Python + streamlink..."
if [[ ! -d "${INSTALL_DIR}/.venv" ]]; then
  python3 -m venv "${INSTALL_DIR}/.venv"
fi
"${INSTALL_DIR}/.venv/bin/pip" install --upgrade pip
"${INSTALL_DIR}/.venv/bin/pip" install --upgrade streamlink
"${INSTALL_DIR}/.venv/bin/pip" install -e "${INSTALL_DIR}"

echo "[5/6] Menulis file .env..."
ENV_FILE="${INSTALL_DIR}/.env"
if [[ ! -f "${ENV_FILE}" ]]; then
  GEN_SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
  cat > "${ENV_FILE}" <<EOF
HOST=${HOST}
PORT=${PORT}
DATA_DIR=${INSTALL_DIR}/data
SAVE_FOLDER=${INSTALL_DIR}/recordings
LOG_FILE=${INSTALL_DIR}/data/app.log
CHECK_INTERVAL=${CHECK_INTERVAL}
MIN_FREE_DISK_GB=${MIN_FREE_DISK_GB}
APP_PIN=${APP_PIN}
APP_USER=admin
APP_SECRET=${GEN_SECRET}
COOKIE_SECURE=${COOKIE_SECURE}
ENABLE_API_DOCS=${ENABLE_API_DOCS}
IA_ACCESS_KEY=${IA_ACCESS_KEY}
IA_SECRET_KEY=${IA_SECRET_KEY}
IA_IDENTIFIER_PREFIX=${IA_IDENTIFIER_PREFIX}
IA_COLLECTION=${IA_COLLECTION}
IA_DELETE_AFTER_UPLOAD=${IA_DELETE_AFTER_UPLOAD}
EOF
  chmod 600 "${ENV_FILE}"
  echo "  .env dibuat di ${ENV_FILE}"
else
  echo "  .env sudah ada, tidak ditimpa."
fi

chown -R "${APP_USER_SYS}:${APP_USER_SYS}" "${INSTALL_DIR}"

echo "[6/6] Memasang & menjalankan service systemd ${SERVICE_NAME}..."
UNIT_FILE="/etc/systemd/system/${SERVICE_NAME}.service"
cat > "${UNIT_FILE}" <<EOF
[Unit]
Description=record-stream Kick live & VOD recorder dashboard
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${APP_USER_SYS}
Group=${APP_USER_SYS}
WorkingDirectory=${INSTALL_DIR}
EnvironmentFile=${ENV_FILE}
Environment="PATH=${INSTALL_DIR}/.venv/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
ExecStart=${INSTALL_DIR}/.venv/bin/uvicorn record_stream.web.app:app --host \${HOST} --port \${PORT}
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now "${SERVICE_NAME}"
sleep 2

echo ""
if systemctl is-active --quiet "${SERVICE_NAME}"; then
  echo "BERHASIL: ${SERVICE_NAME} aktif dan jalan otomatis saat boot."
  echo "Dashboard : http://<IP-VPS>:${PORT}"
  echo "Status    : systemctl status ${SERVICE_NAME}"
  echo "Log       : journalctl -u ${SERVICE_NAME} -f"
  echo "Config    : ${ENV_FILE}"
  if [[ -z "${APP_PIN}" ]]; then
    echo "PERINGATAN: APP_PIN kosong (dashboard terbuka tanpa PIN). Set APP_PIN di ${ENV_FILE} lalu restart service."
  fi
else
  echo "GAGAL: ${SERVICE_NAME} belum aktif. Cek log:" >&2
  journalctl -u "${SERVICE_NAME}" -n 40 --no-pager >&2 || true
  exit 1
fi
