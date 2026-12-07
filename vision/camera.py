"""Captura contínua da webcam USB em thread separada (com fallback simulado)."""

from __future__ import annotations

import logging
import math
import threading
import time
from typing import Optional

import cv2
import numpy as np

import config

logger = logging.getLogger(__name__)


class CameraStream:
    """Mantém sempre o frame mais recente da câmera pronto para streaming e IA."""

    def __init__(self, index: int = config.CAMERA_INDEX) -> None:
        self.index = index
        self.width = config.FRAME_WIDTH
        self.height = config.FRAME_HEIGHT
        self._cap: Optional[cv2.VideoCapture] = None
        self._lock = threading.Lock()
        self._frame: Optional[np.ndarray] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self.simulated = False
        self.fps = 0.0

    def start(self) -> None:
        if self._running:
            return

        cap = cv2.VideoCapture(self.index)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            cap.set(cv2.CAP_PROP_FPS, config.CAMERA_FPS)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            ret, test_frame = cap.read()
            if ret and test_frame is not None:
                self._cap = cap
                self._frame = test_frame
                self.simulated = False
                logger.info("[CÂMERA] Webcam USB %s aberta (%sx%s).", self.index, self.width, self.height)
            else:
                cap.release()
                self.simulated = True
        else:
            self.simulated = True

        if self.simulated:
            logger.warning(
                "[CÂMERA] Nenhuma webcam encontrada no índice %s. Usando feed SIMULADO.",
                self.index,
            )
            self._frame = self._generate_synthetic_frame(0.0)

        self._running = True
        self._thread = threading.Thread(target=self._update_loop, daemon=True)
        self._thread.start()

    def _update_loop(self) -> None:
        t0 = time.time()
        frame_count = 0
        fps_timer = time.time()

        while self._running:
            if self.simulated or self._cap is None:
                frame = self._generate_synthetic_frame(time.time() - t0)
                time.sleep(1.0 / max(1, config.CAMERA_FPS))
            else:
                ret, frame = self._cap.read()
                if not ret or frame is None:
                    time.sleep(0.05)
                    continue
                if frame.shape[1] != self.width or frame.shape[0] != self.height:
                    frame = cv2.resize(frame, (self.width, self.height))

            with self._lock:
                self._frame = frame

            frame_count += 1
            now = time.time()
            if now - fps_timer >= 1.0:
                self.fps = round(frame_count / (now - fps_timer), 1)
                frame_count = 0
                fps_timer = now

    def _generate_synthetic_frame(self, elapsed: float) -> np.ndarray:
        """Gera um frame de teste animado caso não haja webcam conectada."""
        frame = np.zeros((self.height, self.width, 3), dtype=np.uint8)
        frame[:] = (22, 26, 36)

        # Grade de fundo
        for x in range(0, self.width, 40):
            cv2.line(frame, (x, 0), (x, self.height), (34, 40, 54), 1)
        for y in range(0, self.height, 40):
            cv2.line(frame, (0, y), (self.width, y), (34, 40, 54), 1)

        # Objeto móvel para testar detecção de movimento
        cx = int(self.width / 2 + math.sin(elapsed * 1.4) * (self.width * 0.32))
        cy = int(self.height / 2 + math.cos(elapsed * 0.9) * (self.height * 0.18))
        cv2.circle(frame, (cx, cy), 28, (0, 210, 255), -1)
        cv2.circle(frame, (cx, cy), 30, (255, 255, 255), 2)

        cv2.putText(
            frame,
            "MODO CAMERA SIMULADA (conecte uma Webcam USB)",
            (16, self.height - 16),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            (180, 195, 220),
            1,
            cv2.LINE_AA,
        )
        return frame

    def get_frame(self) -> Optional[np.ndarray]:
        with self._lock:
            return None if self._frame is None else self._frame.copy()

    def stop(self) -> None:
        self._running = False
        if self._cap is not None:
            self._cap.release()
            self._cap = None
