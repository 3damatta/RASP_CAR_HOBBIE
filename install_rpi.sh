#!/usr/bin/env bash
set -euo pipefail

REPO_URL="https://github.com/3damatta/RASP_CAR_HOBBIE.git"
INSTALL_DIR="${HOME}/RASP_CAR_HOBBIE"
SERVICE_NAME="raspcar"

echo "=================================================="
echo "   🤖 Instalador Automático RASPCAR (Pi 3B+)"
echo "=================================================="

echo "[1/6] Atualizando pacotes e instalando dependências do sistema..."
sudo apt-get update -y
sudo apt-get install -y \
  git \
  python3 \
  python3-venv \
  python3-pip \
  python3-opencv \
  python3-gpiozero \
  python3-numpy \
  curl

# Garante permissão de acesso à câmera (video) e GPIO
sudo usermod -aG video,gpio "${USER}" 2>/dev/null || true

echo "[2/6] Baixando/atualizando repositório em ${INSTALL_DIR}..."
if [ -d "${INSTALL_DIR}/.git" ]; then
  git -C "${INSTALL_DIR}" pull --ff-only
else
  git clone "${REPO_URL}" "${INSTALL_DIR}"
fi

cd "${INSTALL_DIR}"

echo "[3/6] Configurando ambiente virtual Python (reaproveitando OpenCV/GPIO do sistema)..."
if [ ! -d ".venv" ]; then
  python3 -m venv --system-site-packages .venv
fi

# Instala pacotes leves sem recompilar OpenCV no Pi 3B+
.venv/bin/pip install --upgrade pip
.venv/bin/pip install "flask>=3.0.0" "requests>=2.31.0" "python-dotenv>=1.0.0"

# Só instala opencv via pip se o do sistema não estiver disponível
if ! .venv/bin/python -c "import cv2" 2>/dev/null; then
  echo "   OpenCV do sistema não detectado; instalando opencv-python-headless..."
  .venv/bin/pip install "opencv-python-headless>=4.8.0,<5.0.0"
fi

echo "[4/6] Baixando modelo YOLOv4-tiny (80 objetos COCO)..."
.venv/bin/python download_models.py

if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
fi

echo "[5/6] Configurando serviços systemd (${SERVICE_NAME} e Wi-Fi Híbrido) para iniciar no boot..."
chmod +x "${INSTALL_DIR}/scripts/wifi_hybrid.sh" "${INSTALL_DIR}/scripts/add_wifi.sh" 2>/dev/null || true

# Permite que a página /wifi do painel configure redes (nmcli) e reinicie o Pi sem pedir senha
SUDOERS_FILE="/etc/sudoers.d/raspcar-wifi"
echo "${USER} ALL=(ALL) NOPASSWD: /usr/bin/nmcli, /sbin/reboot, /usr/sbin/reboot" | sudo tee "${SUDOERS_FILE}" > /dev/null
sudo chmod 0440 "${SUDOERS_FILE}"

WIFI_SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}-wifi.service"
sudo tee "${WIFI_SERVICE_FILE}" > /dev/null <<EOF
[Unit]
Description=RASPCAR Hybrid Wi-Fi / Auto-Hotspot Fallback
After=NetworkManager.service
Wants=NetworkManager.service

[Service]
Type=oneshot
ExecStart=/bin/bash ${INSTALL_DIR}/scripts/wifi_hybrid.sh
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF

SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"
sudo tee "${SERVICE_FILE}" > /dev/null <<EOF
[Unit]
Description=RASPCAR Autonomous Vision Robot
After=network-online.target ${SERVICE_NAME}-wifi.service
Wants=network-online.target

[Service]
Type=simple
User=${USER}
WorkingDirectory=${INSTALL_DIR}
ExecStart=${INSTALL_DIR}/.venv/bin/python ${INSTALL_DIR}/app.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable "${SERVICE_NAME}-wifi"
sudo systemctl enable "${SERVICE_NAME}"
sudo systemctl restart "${SERVICE_NAME}"

IP_ADDR=$(hostname -I | awk '{print $1}')

echo "[6/6] Instalação concluída!"
echo "=================================================="
echo "✅ RASPCAR está rodando agora!"
echo "🌐 No Wi-Fi de casa : http://${IP_ADDR:-<IP_DO_RASP>}:5000"
echo "📡 Sem Wi-Fi (Auto) : conecte em 'RASPCAR_WIFI' (senha: raspcar123) -> http://10.42.0.1:5000"
echo ""
echo "Comandos úteis:"
echo "  Cadastrar Wi-Fi  : bash ${INSTALL_DIR}/scripts/add_wifi.sh \"NOME_REDE\" \"SENHA\""
echo "  Ver logs ao vivo : sudo journalctl -u ${SERVICE_NAME} -f"
echo "  Parar o robô     : sudo systemctl stop ${SERVICE_NAME}"
echo "  Reiniciar o robô : sudo systemctl restart ${SERVICE_NAME}"
echo "  Config Telegram  : nano ${INSTALL_DIR}/.env"
echo "=================================================="
