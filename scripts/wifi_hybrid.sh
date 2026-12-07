#!/usr/bin/env bash
# Modo Híbrido Wi-Fi do RASPCAR:
# 1) Lê a rede preferencial salva pelo painel web (/wifi -> wifi_config.json).
# 2) Tenta conectar na rede preferencial ou em qualquer Wi-Fi conhecido por até 20s.
# 3) Se não conseguir conectar, cria automaticamente o Hotspot próprio (padrão: RASPCAR_WIFI)
#    com IP fixo 10.42.0.1 (painel em http://10.42.0.1:5000).

set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "${SCRIPT_DIR}")"
WIFI_JSON="${PROJECT_DIR}/wifi_config.json"

if [ -f "${PROJECT_DIR}/.env" ]; then
  # shellcheck disable=SC1091
  source "${PROJECT_DIR}/.env" 2>/dev/null || true
fi

AP_SSID="${HOTSPOT_SSID:-RASPCAR_WIFI}"
AP_PASS="${HOTSPOT_PASSWORD:-raspcar123}"
PREF_SSID=""
PREF_PASS=""
AP_CON_NAME="raspcar-hotspot"
WIFI_IFACE="${WIFI_INTERFACE:-wlan0}"
WAIT_SECONDS="${WIFI_WAIT_SECONDS:-20}"

# Carrega configurações salvas pela página web /wifi (se existir)
if [ -f "${WIFI_JSON}" ] && command -v python3 >/dev/null 2>&1; then
  eval "$(python3 - "${WIFI_JSON}" <<'PY'
import json, shlex, sys
try:
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        d = json.load(f)
    for key, var in [
        ("preferred_ssid", "PREF_SSID"),
        ("preferred_password", "PREF_PASS"),
        ("hotspot_ssid", "AP_SSID"),
        ("hotspot_password", "AP_PASS"),
    ]:
        val = str(d.get(key, "") or "").strip()
        if val:
            print(f"{var}={shlex.quote(val)}")
except Exception:
    pass
PY
)"
fi

if ! command -v nmcli >/dev/null 2>&1; then
  echo "[WIFI-HYBRID] nmcli (NetworkManager) não encontrado. Pulando fallback de Hotspot."
  exit 0
fi

# Garante que não ficou preso no hotspot antigo durante o boot
nmcli connection down "${AP_CON_NAME}" >/dev/null 2>&1 || true

# Se houver uma rede preferencial configurada pelo painel web, tenta conectar nela primeiro
if [ -n "${PREF_SSID}" ]; then
  echo "[WIFI-HYBRID] Tentando conectar na rede preferencial '${PREF_SSID}'..."
  nmcli device wifi rescan ifname "${WIFI_IFACE}" >/dev/null 2>&1 || true
  sleep 2
  if [ -n "${PREF_PASS}" ]; then
    nmcli device wifi connect "${PREF_SSID}" password "${PREF_PASS}" ifname "${WIFI_IFACE}" >/dev/null 2>&1 || true
  else
    nmcli device wifi connect "${PREF_SSID}" ifname "${WIFI_IFACE}" >/dev/null 2>&1 || true
  fi
fi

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

nmcli connection delete "${AP_CON_NAME}" >/dev/null 2>&1 || true
nmcli connection add type wifi ifname "${WIFI_IFACE}" con-name "${AP_CON_NAME}" autoconnect no ssid "${AP_SSID}"
nmcli connection modify "${AP_CON_NAME}" 802-11-wireless.mode ap 802-11-wireless.band bg ipv4.method shared ipv4.addresses 10.42.0.1/24
nmcli connection modify "${AP_CON_NAME}" wifi-sec.key-mgmt wpa-psk wifi-sec.psk "${AP_PASS}"
nmcli connection up "${AP_CON_NAME}"

echo "[WIFI-HYBRID] Hotspot '${AP_SSID}' ativo! Conecte o celular e abra http://10.42.0.1:5000"
