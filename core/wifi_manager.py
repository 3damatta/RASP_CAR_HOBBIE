"""Gerenciador de Wi-Fi Híbrido para o painel web do RASPCAR.

Salva a rede Wi-Fi preferencial e as configurações do Hotspot em `wifi_config.json`
e sincroniza com o NetworkManager (`nmcli`) no Raspberry Pi. No PC roda em modo simulado.
"""

from __future__ import annotations

import json
import logging
import platform
import shutil
import socket
import subprocess
import threading
import time
from typing import Dict, List

import config

logger = logging.getLogger(__name__)

WIFI_CONFIG_FILE = config.BASE_DIR / "wifi_config.json"


def _is_linux_nmcli() -> bool:
    return platform.system().lower() == "linux" and shutil.which("nmcli") is not None


def _run_cmd(cmd: List[str], timeout: int = 20) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _load_config() -> Dict[str, object]:
    default_cfg: Dict[str, object] = {
        "preferred_ssid": "",
        "preferred_password": "",
        "hotspot_ssid": "RASPCAR_WIFI",
        "hotspot_password": "raspcar123",
        "saved_networks": [],
    }
    if not WIFI_CONFIG_FILE.exists():
        return default_cfg
    try:
        data = json.loads(WIFI_CONFIG_FILE.read_text(encoding="utf-8"))
        default_cfg.update(data)
    except Exception as exc:
        logger.warning("[WIFI] Erro ao ler %s: %s", WIFI_CONFIG_FILE, exc)
    return default_cfg


def _save_config(data: Dict[str, object]) -> None:
    WIFI_CONFIG_FILE.write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def _get_local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


class WifiManager:
    """Fornece leitura, scan, salvamento de Wi-Fi e reinício para o painel `/wifi`."""

    def __init__(self) -> None:
        self.simulated = not _is_linux_nmcli()

    def get_status(self) -> Dict[str, object]:
        cfg = _load_config()
        active_ssid = ""
        mode = "simulated" if self.simulated else "disconnected"
        ip_addr = _get_local_ip()

        if not self.simulated:
            res = _run_cmd(
                ["nmcli", "-t", "-f", "DEVICE,STATE,CONNECTION", "device", "status"]
            )
            for line in res.stdout.splitlines():
                parts = line.split(":")
                if len(parts) >= 3 and parts[0].startswith("wlan"):
                    if parts[1] == "connected":
                        active_ssid = parts[2]
                        mode = "hotspot" if active_ssid == "raspcar-hotspot" else "wifi"
                    break

        return {
            "simulated": self.simulated,
            "mode": mode,
            "active_ssid": active_ssid,
            "ip_address": ip_addr,
            "preferred_ssid": cfg.get("preferred_ssid", ""),
            "hotspot_ssid": cfg.get("hotspot_ssid", "RASPCAR_WIFI"),
            "hotspot_password": cfg.get("hotspot_password", "raspcar123"),
            "saved_networks": cfg.get("saved_networks", []),
        }

    def scan_networks(self) -> List[Dict[str, object]]:
        if self.simulated:
            return [
                {"ssid": "WiFi_Casa_Exemplo", "signal": 88, "security": "WPA2"},
                {"ssid": "Hotspot_Celular", "signal": 74, "security": "WPA2"},
                {"ssid": "Oficina_2.4G", "signal": 52, "security": "WPA2"},
            ]

        res = _run_cmd(
            [
                "sudo",
                "nmcli",
                "-t",
                "-f",
                "SSID,SIGNAL,SECURITY",
                "device",
                "wifi",
                "list",
                "--rescan",
                "yes",
            ],
            timeout=25,
        )
        seen = {}
        for line in res.stdout.splitlines():
            parts = line.split(":")
            if len(parts) < 3:
                continue
            ssid = parts[0].strip()
            if not ssid or ssid == "RASPCAR_WIFI":
                continue
            try:
                signal = int(parts[1])
            except ValueError:
                signal = 0
            security = parts[2].strip() or "Aberta"
            if ssid not in seen or signal > seen[ssid]["signal"]:
                seen[ssid] = {"ssid": ssid, "signal": signal, "security": security}

        return sorted(seen.values(), key=lambda x: x["signal"], reverse=True)

    def save_wifi(self, ssid: str, password: str) -> Dict[str, object]:
        ssid = ssid.strip()
        password = password.strip()
        if not ssid:
            return {"ok": False, "error": "Informe o nome da rede Wi-Fi (SSID)."}

        cfg = _load_config()
        cfg["preferred_ssid"] = ssid
        cfg["preferred_password"] = password

        saved: List[str] = list(cfg.get("saved_networks", []))
        if ssid not in saved:
            saved.insert(0, ssid)
        cfg["saved_networks"] = saved[:10]
        _save_config(cfg)

        if self.simulated:
            return {
                "ok": True,
                "message": f"[Simulado] Rede '{ssid}' salva! No Raspberry Pi, ao reiniciar ele tentará conectar nela primeiro.",
            }

        # Cria/atualiza perfil no NetworkManager sem derrubar a sessão atual do usuário
        _run_cmd(["sudo", "nmcli", "connection", "delete", ssid])
        add_cmd = [
            "sudo",
            "nmcli",
            "connection",
            "add",
            "type",
            "wifi",
            "ifname",
            "wlan0",
            "con-name",
            ssid,
            "ssid",
            ssid,
            "autoconnect",
            "yes",
        ]
        if password:
            add_cmd += ["wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", password]

        res = _run_cmd(add_cmd)
        if res.returncode != 0:
            logger.warning("[WIFI] Erro nmcli add: %s", res.stderr.strip())
            return {
                "ok": True,
                "message": (
                    f"Rede '{ssid}' salva em wifi_config.json. "
                    "Ao reiniciar o Raspberry Pi, o script híbrido tentará conectar nela."
                ),
            }

        _run_cmd(
            [
                "sudo",
                "nmcli",
                "connection",
                "modify",
                ssid,
                "connection.autoconnect-priority",
                "100",
            ]
        )
        return {
            "ok": True,
            "message": f"Rede '{ssid}' salva com prioridade máxima! Reinicie o Raspberry Pi para testar a conexão.",
        }

    def save_hotspot(self, ssid: str, password: str) -> Dict[str, object]:
        ssid = ssid.strip()
        password = password.strip()
        if not ssid:
            return {"ok": False, "error": "Informe o nome do Hotspot."}
        if len(password) < 8:
            return {
                "ok": False,
                "error": "A senha do Hotspot precisa ter pelo menos 8 caracteres (padrão WPA2).",
            }

        cfg = _load_config()
        cfg["hotspot_ssid"] = ssid
        cfg["hotspot_password"] = password
        _save_config(cfg)
        return {
            "ok": True,
            "message": f"Hotspot de contingência atualizado para '{ssid}'. Será usado quando nenhum Wi-Fi conhecido for encontrado.",
        }

    def delete_wifi(self, ssid: str) -> Dict[str, object]:
        ssid = ssid.strip()
        cfg = _load_config()
        saved = [s for s in cfg.get("saved_networks", []) if s != ssid]
        cfg["saved_networks"] = saved
        if cfg.get("preferred_ssid") == ssid:
            cfg["preferred_ssid"] = saved[0] if saved else ""
            cfg["preferred_password"] = ""
        _save_config(cfg)

        if not self.simulated:
            _run_cmd(["sudo", "nmcli", "connection", "delete", ssid])

        return {"ok": True, "message": f"Rede '{ssid}' removida."}

    def reboot_device(self) -> Dict[str, object]:
        if self.simulated:
            return {
                "ok": True,
                "message": "[Simulado] Reinício ignorado no PC. No Raspberry Pi, este botão reinicia o sistema para aplicar o novo Wi-Fi.",
            }

        def _do_reboot() -> None:
            time.sleep(1.5)
            _run_cmd(["sudo", "reboot"])

        threading.Thread(target=_do_reboot, daemon=True).start()
        return {
            "ok": True,
            "message": "Reiniciando o Raspberry Pi... Aguarde ~30s e reconecte no Wi-Fi escolhido (ou em RASPCAR_WIFI se não encontrar).",
        }
