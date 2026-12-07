"""Sistema de alertas: salva fotos em disco, alimenta o painel web e envia via Telegram."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Deque, Dict, List

import cv2
import numpy as np
import requests

import config

logger = logging.getLogger(__name__)


class AlertManager:
    """Gerencia histórico de alertas, capturas de imagem e notificações Telegram."""

    def __init__(self, max_history: int = 30) -> None:
        self._lock = threading.Lock()
        self._history: Deque[Dict[str, object]] = deque(maxlen=max_history)
        self._last_alert_time = 0.0

    @property
    def telegram_enabled(self) -> bool:
        return bool(config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID)

    def can_trigger(self, cooldown: float = config.ALERT_COOLDOWN_SECONDS) -> bool:
        return (time.time() - self._last_alert_time) >= cooldown

    def trigger_alert(
        self,
        title: str,
        message: str,
        frame: np.ndarray,
        force: bool = False,
    ) -> Dict[str, object] | None:
        """Salva foto do evento, registra no histórico e envia para o Telegram (em thread)."""
        now = time.time()
        if not force and not self.can_trigger():
            return None

        self._last_alert_time = now
        timestamp = datetime.now()
        filename = f"alert_{timestamp.strftime('%Y%m%d_%H%M%S')}.jpg"
        filepath = config.CAPTURES_DIR / filename

        cv2.imwrite(str(filepath), frame)

        entry: Dict[str, object] = {
            "id": int(now * 1000),
            "time": timestamp.strftime("%H:%M:%S"),
            "date": timestamp.strftime("%d/%m/%Y"),
            "title": title,
            "message": message,
            "image": filename,
            "telegram_sent": False,
        }

        with self._lock:
            self._history.appendleft(entry)

        logger.info("[ALERTA] %s — %s (%s)", title, message, filename)

        if self.telegram_enabled:
            threading.Thread(
                target=self._send_telegram_photo,
                args=(filepath, f"🤖 RASPCAR: {title}\n{message}", entry),
                daemon=True,
            ).start()

        return entry

    def _send_telegram_photo(
        self, filepath: Path, caption: str, entry: Dict[str, object]
    ) -> None:
        url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendPhoto"
        try:
            with open(filepath, "rb") as photo:
                resp = requests.post(
                    url,
                    data={"chat_id": config.TELEGRAM_CHAT_ID, "caption": caption},
                    files={"photo": photo},
                    timeout=15,
                )
            if resp.ok:
                entry["telegram_sent"] = True
                logger.info("[TELEGRAM] Foto enviada com sucesso.")
            else:
                logger.warning("[TELEGRAM] Erro %s: %s", resp.status_code, resp.text)
        except Exception as exc:
            logger.warning("[TELEGRAM] Falha ao enviar alerta: %s", exc)

    def get_history(self) -> List[Dict[str, object]]:
        with self._lock:
            return list(self._history)
