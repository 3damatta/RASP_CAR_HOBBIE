"""Driver para Ponte H L298N (2 esteiras) direto nas GPIOs do Raspberry Pi.

Usa `gpiozero` quando rodando no Raspberry Pi e cai automaticamente em modo
simulado quando executado em PC (Windows/Linux/Mac) para testes.
"""

from __future__ import annotations

import logging
import platform
import threading
from typing import Dict

import config

logger = logging.getLogger(__name__)


def _should_simulate() -> bool:
    if config.SIMULATION_MODE == "true":
        return True
    if config.SIMULATION_MODE == "false":
        return False
    # Detecção automática: Raspberry Pi roda Linux em ARM
    if platform.system().lower() != "linux":
        return True
    try:
        with open("/proc/device-tree/model", "r", encoding="utf-8") as f:
            return "raspberry pi" not in f.read().lower()
    except OSError:
        return True


class TrackedRobotMotors:
    """Controla as duas esteiras do robô via ponte H L298N (IN1/IN2/ENA e IN3/IN4/ENB)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.simulated = _should_simulate()
        self.left_speed = 0.0
        self.right_speed = 0.0
        self.last_action = "PARADO"
        self._left_in1 = None
        self._left_in2 = None
        self._left_ena = None
        self._right_in3 = None
        self._right_in4 = None
        self._right_enb = None

        if not self.simulated:
            self._init_gpio()
        else:
            logger.info("[MOTORES] Iniciando em MODO SIMULADO (sem GPIO físico).")

    def _init_gpio(self) -> None:
        try:
            from gpiozero import DigitalOutputDevice, PWMOutputDevice

            self._left_in1 = DigitalOutputDevice(config.MOTOR_LEFT_IN1)
            self._left_in2 = DigitalOutputDevice(config.MOTOR_LEFT_IN2)
            self._left_ena = PWMOutputDevice(config.MOTOR_LEFT_ENA, frequency=1000)

            self._right_in3 = DigitalOutputDevice(config.MOTOR_RIGHT_IN3)
            self._right_in4 = DigitalOutputDevice(config.MOTOR_RIGHT_IN4)
            self._right_enb = PWMOutputDevice(config.MOTOR_RIGHT_ENB, frequency=1000)

            logger.info(
                "[MOTORES] L298N inicializada nas GPIOs (Esq: %s/%s/%s, Dir: %s/%s/%s).",
                config.MOTOR_LEFT_IN1,
                config.MOTOR_LEFT_IN2,
                config.MOTOR_LEFT_ENA,
                config.MOTOR_RIGHT_IN3,
                config.MOTOR_RIGHT_IN4,
                config.MOTOR_RIGHT_ENB,
            )
        except Exception as exc:
            logger.warning(
                "[MOTORES] Falha ao inicializar GPIO (%s). Alternando para MODO SIMULADO.",
                exc,
            )
            self.simulated = True

    @staticmethod
    def _clamp(value: float) -> float:
        return max(-1.0, min(1.0, float(value)))

    def _apply_channel(self, speed: float, in_a, in_b, pwm) -> None:
        if self.simulated or in_a is None:
            return
        if speed > 0.02:
            in_a.on()
            in_b.off()
            pwm.value = abs(speed)
        elif speed < -0.02:
            in_a.off()
            in_b.on()
            pwm.value = abs(speed)
        else:
            in_a.off()
            in_b.off()
            pwm.value = 0.0

    def set_motors(self, left: float, right: float, action: str = "") -> None:
        """Define velocidade das esteiras esquerda e direita (-1.0 a +1.0)."""
        left_clamped = self._clamp(left) * config.LEFT_MOTOR_TRIM
        right_clamped = self._clamp(right) * config.RIGHT_MOTOR_TRIM

        with self._lock:
            self.left_speed = round(left_clamped, 2)
            self.right_speed = round(right_clamped, 2)
            if action:
                self.last_action = action
            else:
                self.last_action = self._infer_action(self.left_speed, self.right_speed)

            self._apply_channel(
                self.left_speed, self._left_in1, self._left_in2, self._left_ena
            )
            self._apply_channel(
                self.right_speed, self._right_in3, self._right_in4, self._right_enb
            )

    @staticmethod
    def _infer_action(left: float, right: float) -> str:
        if abs(left) < 0.05 and abs(right) < 0.05:
            return "PARADO"
        if left > 0 and right > 0:
            if abs(left - right) < 0.15:
                return "FRENTE"
            return "CURVA DIREITA" if left > right else "CURVA ESQUERDA"
        if left < 0 and right < 0:
            return "RÉ"
        if left < 0 < right:
            return "GIRANDO ESQUERDA"
        return "GIRANDO DIREITA"

    def forward(self, speed: float = 0.65) -> None:
        self.set_motors(speed, speed, "FRENTE")

    def backward(self, speed: float = 0.65) -> None:
        self.set_motors(-speed, -speed, "RÉ")

    def turn_left(self, speed: float = 0.60) -> None:
        self.set_motors(-speed, speed, "GIRANDO ESQUERDA")

    def turn_right(self, speed: float = 0.60) -> None:
        self.set_motors(speed, -speed, "GIRANDO DIREITA")

    def stop(self) -> None:
        self.set_motors(0.0, 0.0, "PARADO")

    def get_state(self) -> Dict[str, object]:
        with self._lock:
            return {
                "left_speed": self.left_speed,
                "right_speed": self.right_speed,
                "action": self.last_action,
                "simulated": self.simulated,
            }

    def cleanup(self) -> None:
        self.stop()
        for dev in (
            self._left_in1,
            self._left_in2,
            self._left_ena,
            self._right_in3,
            self._right_in4,
            self._right_enb,
        ):
            if dev is not None:
                try:
                    dev.close()
                except Exception:
                    pass
