#!/usr/bin/env bash
# Cadastra uma nova rede Wi-Fi no Raspberry Pi para o Modo Híbrido.
# Uso: bash scripts/add_wifi.sh "NOME_DO_WIFI" "SENHA_DO_WIFI"

set -euo pipefail

if [ "$#" -lt 2 ]; then
  echo "Uso: bash $0 \"NOME_DO_WIFI\" \"SENHA_DO_WIFI\""
  exit 1
fi

SSID="$1"
PASS="$2"

if ! command -v nmcli >/dev/null 2>&1; then
  echo "Erro: nmcli não encontrado. Use 'sudo raspi-config' -> System Options -> Wireless LAN."
  exit 1
fi

echo "Cadastrando e conectando na rede '${SSID}'..."
sudo nmcli device wifi connect "${SSID}" password "${PASS}" || \
  sudo nmcli connection add type wifi ifname wlan0 con-name "${SSID}" ssid "${SSID}" wifi-sec.key-mgmt wpa-psk wifi-sec.psk "${PASS}"

echo "✅ Rede '${SSID}' salva! O Raspberry Pi vai priorizar essa rede ao ligar."
