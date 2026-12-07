"""Driver para sensor ultrassônico HC-SR04 ligado às GPIOs do Raspberry Pi.

ATENÇÃO: o pino ECHO do HC-SR04 trabalha em 5V. Use um divisor de tensão
(ex: resistor 1kΩ + 2kΩ) antes de ligar à GPIO do Raspberry Pi (máx. 3.3V).
"""

from __future__ import annotations

import logging
import statistics
import threading
import time
from collections import deque
from typing import Optional

import config
from hardware.motors import _should_simulate

logger = logging.getLogger(__name__)


class UltrasonicSensor:
    """Lê a distância frontal em centímetros em segundo plano com filtro de mediana."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.simulated = _should_simulate()
        self._sensor = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._samples: deque[float] = deque(maxlen=3)
        self._distance_cm: float = 120.0
        self._simulated_distance_cm: float = 120.0

        if not self.simulated:
            self._init_gpio()
        else:
            logger.info("[ULTRASSOM] Iniciando em MODO SIMULADO (distância padrão 120 cm).")

    def _init_gpio(self) -> None:
        try:
            from gpiozero import DistanceSensor

            self._sensor = DistanceSensor(
                echo=config.ULTRASONIC_ECHO,
                trigger=config.ULTRASONIC_TRIG,
                max_distance=3.0,
            )
            logger.info(
                "[ULTRASSOM] HC-SR04 inicializado (TRIG=%s, ECHO=%s).",
                config.ULTRASONIC_TRIG,
                config.ULTRASONIC_ECHO,
            )
        except Exception as exc:
            logger.warning(
                "[ULTRASSOM] Falha ao inicializar HC-SR04 (%s). Alternando para MODO SIMULADO.",
                exc,
            )
            self.simulated = True

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while self._running:
            if self.simulated or self._sensor is None:
                with self._lock:
                    self._distance_cm = self._simulated_distance_cm
                time.sleep(0.15)
                continue

            try:
                raw_cm = round(self._sensor.distance * 100.0, 1)
                if 2.0 <= raw_cm <= 300.0:
                    self._samples.append(raw_cm)
                    filtered = round(statistics.median(self._samples), 1)
                    with self._lock:
                        self._distance_cm = filtered
            except Exception as exc:
                logger.debug("[ULTRASSOM] Erro de leitura: %s", exc)

            time.sleep(0.08)

    def get_distance_cm(self) -> float:
        with self._lock:
            return self._distance_cm

    def set_simulated_distance(self, cm: float) -> None:
        """Permite testar o freio de emergência pelo painel web em modo simulado."""
        with self._lock:
            self._simulated_distance_cm = max(5.0, min(300.0, float(cm)))
            if self.simulated:
                self._distance_cm = self._simulated_distance_cm

    def is_obstacle_close(self) -> bool:
        return self.get_distance_cm() <= config.OBSTACLE_STOP_CM

    def stop(self) -> None:
        self._running = False
        if self._sensor is not None:
            try:
                self._sensor.close()
            except Exception:
                pass
