#!/usr/bin/env bash
# Modo Híbrido Wi-Fi do RASPCAR:
# 1) Aguarda até 20s o Raspberry Pi conectar em alguma rede Wi-Fi conhecida.
# 2) Se não conseguir conectar, cria automaticamente o Hotspot RASPCAR_WIFI
#    com IP fixo 10.42.0.1 (painel em http://10.42.0.1:5000).

set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "${SCRIPT_DIR}")"

if [ -f "${PROJECT_DIR}/.env" ]; then
  # shellcheck disable=SC1091
  source "${PROJECT_DIR}/.env" 2>/dev/null || true
fi

AP_SSID="${HOTSPOT_SSID:-RASPCAR_WIFI}"
AP_PASS="${HOTSPOT_PASSWORD:-raspcar123}"
AP_CON_NAME="raspcar-hotspot"
WIFI_IFACE="${WIFI_INTERFACE:-wlan0}"
WAIT_SECONDS="${WIFI_WAIT_SECONDS:-20}"

if ! command -v nmcli >/dev/null 2>&1; then
  echo "[WIFI-HYBRID] nmcli (NetworkManager) não encontrado. Pulando fallback de Hotspot."
  exit 0
fi

# Garante que não ficou preso no hotspot antigo durante o boot
nmcli connection down "${AP_CON_NAME}" >/dev/null 2>&1 || true

echo "[WIFI-HYBRID] Aguardando conexão Wi-Fi conhecida por até ${WAIT_SECONDS}s..."
for _ in $(seq 1 "${WAIT_SECONDS}"); do
  STATE=$(nmcli -t -f DEVICE,STATE device status | awk -F: -v dev="${WIFI_IFACE}" '$1==dev {print $2}')
  ACTIVE_CON=$(nmcli -t -f DEVICE,CONNECTION device status | awk -F: -v dev="${WIFI_IFACE}" '$1==dev {print $2}')
  if [ "${STATE}" = "connected" ] && [ "${ACTIVE_CON}" != "${AP_CON_NAME}" ]; then
    IP_ADDR=$(hostname -I | awk '{print $1}')
    echo "[WIFI-HYBRID] Conectado à rede '${ACTIVE_CON}' (IP: ${IP_ADDR}). Modo Wi-Fi normal ativo."
    exit 0
  fi
  sleep 1
done

echo "[WIFI-HYBRID] Nenhuma rede Wi-Fi conhecida encontrada. Ativando Hotspot '${AP_SSID}'..."

# Remove perfil antigo do hotspot se existir e cria com as credenciais atuais
nmcli connection delete "${AP_CON_NAME}" >/dev/null 2>&1 || true
nmcli connection add type wifi ifname "${WIFI_IFACE}" con-name "${AP_CON_NAME}" autoconnect no ssid "${AP_SSID}"
nmcli connection modify "${AP_CON_NAME}" 802-11-wireless.mode ap 802-11-wireless.band bg ipv4.method shared ipv4.addresses 10.42.0.1/24
nmcli connection modify "${AP_CON_NAME}" wifi-sec.key-mgmt wpa-psk wifi-sec.psk "${AP_PASS}"
nmcli connection up "${AP_CON_NAME}"

echo "[WIFI-HYBRID] Hotspot '${AP_SSID}' ativo! Conecte o celular e abra http://10.42.0.1:5000"
