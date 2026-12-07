"""Controlador central do robô: integra câmera, IA, ultrassom, motores e modos autônomos."""

from __future__ import annotations

import logging
import threading
import time
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

import config
from core.alerts import AlertManager
from hardware.motors import TrackedRobotMotors
from hardware.ultrasonic import UltrasonicSensor
from vision.camera import CameraStream
from vision.detector import CLASS_LABELS_PT, Detection, VisionDetector

logger = logging.getLogger(__name__)

VALID_MODES = ("manual", "follow_me", "search_target", "sentinel")


class RobotController:
    """Orquestra o loop de percepção e decisão em tempo real."""

    def __init__(self) -> None:
        self.motors = TrackedRobotMotors()
        self.ultrasonic = UltrasonicSensor()
        self.camera = CameraStream()
        self.detector = VisionDetector()
        self.alerts = AlertManager()

        self._lock = threading.Lock()
        self._running = False
        self._thread: Optional[threading.Thread] = None

        self.mode: str = "manual"
        self.target_label: str = config.SEARCH_DEFAULT_TARGET
        self.safety_brake: bool = True
        self.patrol_enabled: bool = config.PATROL_ENABLED_DEFAULT
        self.status_text: str = "Pronto (controle manual)"
        self.manual_speed: float = 0.70

        self._detections: List[Detection] = []
        self._motion_boxes: List[Tuple[int, int, int, int]] = []
        self._latest_jpeg: Optional[bytes] = None
        self._frame_counter: int = 0
        self._target_found_notified: bool = False
        self._search_phase_start: float = time.time()
        self._patrol_last_turn: float = time.time()
        self._patrol_turning_until: float = 0.0

    def start(self) -> None:
        if self._running:
            return
        self.ultrasonic.start()
        self.camera.start()
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        logger.info("[ROBÔ] Controlador iniciado.")

    def stop(self) -> None:
        self._running = False
        self.motors.cleanup()
        self.ultrasonic.stop()
        self.camera.stop()

    # ------------------------------------------------------------------
    # Comandos vindos do painel web
    # ------------------------------------------------------------------
    def set_mode(self, mode: str) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Modo inválido: {mode}")
        with self._lock:
            self.mode = mode
            self._target_found_notified = False
            self._search_phase_start = time.time()
            self._patrol_last_turn = time.time()
            self._patrol_turning_until = 0.0
            self.detector.reset_motion()
            self._motion_boxes = []
        self.motors.stop()
        if mode == "manual":
            self.status_text = "Controle manual ativo"
        elif mode == "follow_me":
            self.status_text = "Procurando pessoa para seguir..."
        elif mode == "search_target":
            alvo_pt = CLASS_LABELS_PT.get(self.target_label, self.target_label)
            self.status_text = f"Buscando alvo: {alvo_pt}..."
        elif mode == "sentinel":
            self.status_text = "Sentinela armada — vigiando movimento"
        logger.info("[ROBÔ] Modo alterado para: %s", mode)

    def set_target(self, target_label: str) -> None:
        with self._lock:
            self.target_label = target_label.strip().lower()
            self._target_found_notified = False
            if self.mode == "search_target":
                alvo_pt = CLASS_LABELS_PT.get(self.target_label, self.target_label)
                self.status_text = f"Buscando alvo: {alvo_pt}..."

    def set_options(
        self,
        safety_brake: Optional[bool] = None,
        patrol_enabled: Optional[bool] = None,
        manual_speed: Optional[float] = None,
    ) -> None:
        with self._lock:
            if safety_brake is not None:
                self.safety_brake = bool(safety_brake)
            if patrol_enabled is not None:
                self.patrol_enabled = bool(patrol_enabled)
            if manual_speed is not None:
                self.manual_speed = max(0.25, min(1.0, float(manual_speed)))

    def manual_command(self, action: str) -> None:
        with self._lock:
            if self.mode != "manual":
                self.mode = "manual"
                self.status_text = "Controle manual assumido"
            speed = self.manual_speed
            brake = self.safety_brake

        distance = self.ultrasonic.get_distance_cm()
        if action == "forward":
            if brake and distance <= config.OBSTACLE_STOP_CM:
                self.motors.stop()
                self.status_text = f"Freio de segurança! Obstáculo a {distance:.0f} cm"
                return
            self.motors.forward(speed)
            self.status_text = "Manual: Frente"
        elif action == "backward":
            self.motors.backward(speed)
            self.status_text = "Manual: Ré"
        elif action == "left":
            self.motors.turn_left(speed)
            self.status_text = "Manual: Esquerda"
        elif action == "right":
            self.motors.turn_right(speed)
            self.status_text = "Manual: Direita"
        else:
            self.motors.stop()
            self.status_text = "Manual: Parado"

    def capture_manual_snapshot(self) -> Optional[Dict[str, object]]:
        frame = self.camera.get_frame()
        if frame is None:
            return None
        return self.alerts.trigger_alert(
            "Foto Manual", "Captura solicitada pelo painel web.", frame, force=True
        )

    # ------------------------------------------------------------------
    # Loop principal de visão + autonomia
    # ------------------------------------------------------------------
    def _loop(self) -> None:
        while self._running:
            frame = self.camera.get_frame()
            if frame is None:
                time.sleep(0.05)
                continue

            self._frame_counter += 1
            distance_cm = self.ultrasonic.get_distance_cm()

            with self._lock:
                mode = self.mode
                target_label = self.target_label
                safety_brake = self.safety_brake
                patrol_enabled = self.patrol_enabled

            # Roda detecção de objetos periodicamente para aliviar a CPU do Pi 3B+
            if self._frame_counter % max(1, config.DETECTION_EVERY_N_FRAMES) == 0:
                self._detections = self.detector.detect_objects(frame)

            # Executa lógica do modo ativo
            if mode == "manual":
                self._motion_boxes = []
                if (
                    safety_brake
                    and distance_cm <= config.OBSTACLE_STOP_CM
                    and self.motors.left_speed > 0
                    and self.motors.right_speed > 0
                ):
                    self.motors.stop()
                    self.status_text = f"Freio automático! Obstáculo a {distance_cm:.0f} cm"

            elif mode == "follow_me":
                self._motion_boxes = []
                self._run_follow_me(distance_cm)

            elif mode == "search_target":
                self._motion_boxes = []
                self._run_search_target(frame, target_label, distance_cm)

            elif mode == "sentinel":
                self._run_sentinel(frame, patrol_enabled)

            # Desenha overlay e codifica JPEG para streaming MJPEG
            highlight = "person" if mode == "follow_me" else (target_label if mode == "search_target" else "")
            annotated = self.detector.draw_overlay(
                frame=frame,
                detections=self._detections,
                motion_boxes=self._motion_boxes,
                mode=mode,
                status_text=self.status_text,
                distance_cm=distance_cm,
                target_label=highlight,
            )

            ok, buf = cv2.imencode(
                ".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), config.JPEG_QUALITY]
            )
            if ok:
                with self._lock:
                    self._latest_jpeg = buf.tobytes()

            time.sleep(0.02)

    def _run_follow_me(self, distance_cm: float) -> None:
        if distance_cm <= config.OBSTACLE_STOP_CM:
            self.motors.stop()
            self.status_text = f"Follow-Me: obstáculo a {distance_cm:.0f} cm"
            return

        people = [d for d in self._detections if d.label == "person"]
        if not people:
            self.motors.stop()
            self.status_text = "Follow-Me: aguardando pessoa..."
            return

        person = people[0]  # Maior pessoa no frame
        error_x = person.center_x - 0.5  # Negativo = esquerda, positivo = direita

        if abs(error_x) > config.FOLLOW_DEADZONE_X:
            if error_x < 0:
                self.motors.turn_left(config.TURN_SPEED)
                self.status_text = "Follow-Me: centralizando à esquerda"
            else:
                self.motors.turn_right(config.TURN_SPEED)
                self.status_text = "Follow-Me: centralizando à direita"
            return

        if person.area_ratio < config.FOLLOW_MAX_AREA_RATIO:
            speed = config.FOLLOW_SPEED
            if distance_cm <= config.OBSTACLE_CAUTION_CM:
                speed *= 0.65
            self.motors.forward(speed)
            self.status_text = "Follow-Me: seguindo pessoa"
        else:
            self.motors.stop()
            self.status_text = "Follow-Me: distância segura atingida"

    def _run_search_target(
        self, frame: np.ndarray, target_label: str, distance_cm: float
    ) -> None:
        alvo_pt = CLASS_LABELS_PT.get(target_label, target_label)
        matches = [d for d in self._detections if d.label == target_label]

        if matches:
            target = matches[0]
            error_x = target.center_x - 0.5

            if (
                target.area_ratio >= config.SEARCH_STOP_AREA_RATIO
                or distance_cm <= config.OBSTACLE_STOP_CM + 10
            ):
                self.motors.stop()
                self.status_text = f"Alvo '{alvo_pt}' encontrado!"
                if not self._target_found_notified:
                    self._target_found_notified = True
                    self.alerts.trigger_alert(
                        f"Alvo encontrado: {alvo_pt}",
                        f"Robô parou em frente ao alvo ({int(target.confidence * 100)}% confiança).",
                        frame,
                        force=True,
                    )
                return

            if abs(error_x) > config.FOLLOW_DEADZONE_X:
                if error_x < 0:
                    self.motors.turn_left(config.SEARCH_SPIN_SPEED)
                    self.status_text = f"Alvo '{alvo_pt}' à esquerda"
                else:
                    self.motors.turn_right(config.SEARCH_SPIN_SPEED)
                    self.status_text = f"Alvo '{alvo_pt}' à direita"
            else:
                self.motors.forward(config.SEARCH_FORWARD_SPEED)
                self.status_text = f"Aproximando de '{alvo_pt}'..."
            return

        # Alvo não visível: ciclo simples de exploração (gira 2.5s, anda 2.0s se livre)
        self._target_found_notified = False
        elapsed = (time.time() - self._search_phase_start) % 4.5
        if distance_cm <= config.OBSTACLE_CAUTION_CM:
            self.motors.turn_right(config.SEARCH_SPIN_SPEED)
            self.status_text = f"Desviando obstáculo ({distance_cm:.0f} cm)..."
        elif elapsed < 2.5:
            self.motors.turn_right(config.SEARCH_SPIN_SPEED)
            self.status_text = f"Varrendo ambiente por '{alvo_pt}'..."
        else:
            self.motors.forward(config.SEARCH_FORWARD_SPEED)
            self.status_text = f"Explorando em busca de '{alvo_pt}'..."

    def _run_sentinel(self, frame: np.ndarray, patrol_enabled: bool) -> None:
        now = time.time()

        # Se patrulha estiver ligada, faz um giro curto a cada 12s e pausa detecção durante o giro
        if patrol_enabled:
            if now < self._patrol_turning_until:
                self.motors.turn_right(0.45)
                self.detector.reset_motion()
                self._motion_boxes = []
                self.status_text = "Patrulha: mudando ângulo de visão..."
                return
            if now - self._patrol_last_turn >= 12.0:
                self._patrol_last_turn = now
                self._patrol_turning_until = now + 0.9
                return

        self.motors.stop()
        has_motion, area, boxes = self.detector.detect_motion(frame)
        self._motion_boxes = boxes

        if has_motion:
            detected_names = sorted({d.label_pt for d in self._detections})
            extra = f" Objetos: {', '.join(detected_names)}." if detected_names else ""
            self.status_text = f"MOVIMENTO DETECTADO! (área {area})"
            self.alerts.trigger_alert(
                "Movimento Detectado",
                f"Sensor visual da Sentinela disparou.{extra}",
                frame,
            )
        else:
            self.status_text = "Sentinela ativa — ambiente tranquilo"

    # ------------------------------------------------------------------
    # Streaming e telemetria
    # ------------------------------------------------------------------
    def get_latest_jpeg(self) -> Optional[bytes]:
        with self._lock:
            return self._latest_jpeg

    def get_telemetry(self) -> Dict[str, object]:
        with self._lock:
            return {
                "mode": self.mode,
                "target_label": self.target_label,
                "safety_brake": self.safety_brake,
                "patrol_enabled": self.patrol_enabled,
                "manual_speed": self.manual_speed,
                "status_text": self.status_text,
                "distance_cm": self.ultrasonic.get_distance_cm(),
                "ultrasonic_simulated": self.ultrasonic.simulated,
                "camera_simulated": self.camera.simulated,
                "camera_fps": self.camera.fps,
                "detector_backend": self.detector.backend,
                "telegram_enabled": self.alerts.telegram_enabled,
                "motors": self.motors.get_state(),
                "detections": [d.to_dict() for d in self._detections[:8]],
                "alerts": self.alerts.get_history()[:10],
            }
