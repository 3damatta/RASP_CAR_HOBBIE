"""Detector de objetos (YOLOv4-tiny via OpenCV DNN) e detector de movimento."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

import config

logger = logging.getLogger(__name__)

# Tradução amigável das classes COCO mais comuns em ambientes internos
CLASS_LABELS_PT: Dict[str, str] = {
    "person": "Pessoa",
    "cat": "Gato",
    "dog": "Cachorro",
    "bottle": "Garrafa",
    "cup": "Copo/Caneca",
    "chair": "Cadeira",
    "couch": "Sofa",
    "bed": "Cama",
    "dining table": "Mesa",
    "tv": "TV/Monitor",
    "laptop": "Notebook",
    "cell phone": "Celular",
    "backpack": "Mochila",
    "handbag": "Bolsa",
    "potted plant": "Planta",
    "book": "Livro",
    "clock": "Relogio",
    "vase": "Vaso",
    "car": "Carro",
    "bicycle": "Bicicleta",
    "motorcycle": "Moto",
    "sports ball": "Bola",
    "teddy bear": "Urso",
    "scissors": "Tesoura",
    "remote": "Controle",
    "keyboard": "Teclado",
    "mouse": "Mouse",
}

# Lista de alvos sugeridos no painel web para o modo Busca Ativa
SUGGESTED_TARGETS = [
    ("person", "Pessoa"),
    ("bottle", "Garrafa"),
    ("cup", "Copo / Caneca"),
    ("chair", "Cadeira"),
    ("dog", "Cachorro"),
    ("cat", "Gato"),
    ("backpack", "Mochila"),
    ("cell phone", "Celular"),
    ("sports ball", "Bola"),
    ("potted plant", "Planta"),
    ("tv", "TV / Monitor"),
]


@dataclass
class Detection:
    label: str           # Nome COCO em inglês (ex: "person", "bottle")
    label_pt: str        # Nome amigável em PT-BR
    confidence: float    # 0.0 a 1.0
    box: Tuple[int, int, int, int]  # (x, y, w, h)
    center_x: float      # Centro X normalizado (0.0 a 1.0)
    center_y: float      # Centro Y normalizado (0.0 a 1.0)
    area_ratio: float    # Fração da área do frame ocupada (0.0 a 1.0)

    def to_dict(self) -> Dict[str, object]:
        return {
            "label": self.label,
            "label_pt": self.label_pt,
            "confidence": round(self.confidence, 2),
            "box": list(self.box),
            "center_x": round(self.center_x, 3),
            "area_ratio": round(self.area_ratio, 3),
        }


class VisionDetector:
    """Executa detecção de objetos (YOLOv4-tiny) e detecção de movimento."""

    def __init__(self) -> None:
        self.backend = "none"
        self._net = None
        self._output_layers: List[str] = []
        self._classes: List[str] = []
        self._hog = None
        self._prev_gray: Optional[np.ndarray] = None

        self._load_detector()

    def _load_detector(self) -> None:
        if (
            config.YOLO_WEIGHTS.exists()
            and config.YOLO_CFG.exists()
            and config.YOLO_NAMES.exists()
        ):
            try:
                with open(config.YOLO_NAMES, "r", encoding="utf-8") as f:
                    self._classes = [line.strip() for line in f if line.strip()]

                net = cv2.dnn.readNetFromDarknet(
                    str(config.YOLO_CFG), str(config.YOLO_WEIGHTS)
                )
                net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
                net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)

                layer_names = net.getLayerNames()
                unconnected = net.getUnconnectedOutLayers()
                self._output_layers = [
                    layer_names[int(i) - 1] for i in np.array(unconnected).flatten()
                ]
                self._net = net
                self.backend = "yolov4-tiny"
                logger.info(
                    "[VISÃO] YOLOv4-tiny carregado com sucesso (%d classes).",
                    len(self._classes),
                )
                return
            except Exception as exc:
                logger.warning("[VISÃO] Falha ao carregar YOLOv4-tiny: %s", exc)

        # Fallback nativo do OpenCV (detecta pessoas sem precisar baixar pesos)
        if hasattr(cv2, "HOGDescriptor"):
            self._hog = cv2.HOGDescriptor()
            self._hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
            self.backend = "hog-fallback"
            logger.warning(
                "[VISÃO] Pesos YOLOv4-tiny não encontrados em %s. Usando fallback HOG (apenas pessoas). "
                "Execute 'python download_models.py' para ativar 80 objetos.",
                config.MODELS_DIR,
            )
        else:
            self.backend = "motion-only"
            logger.warning(
                "[VISÃO] OpenCV sem suporte a Darknet/HOG. Usando apenas detecção de movimento."
            )

    def detect_objects(self, frame: np.ndarray) -> List[Detection]:
        if self.backend == "yolov4-tiny" and self._net is not None:
            return self._detect_yolo(frame)
        if self.backend == "hog-fallback" and self._hog is not None:
            return self._detect_hog(frame)
        return []

    def _detect_yolo(self, frame: np.ndarray) -> List[Detection]:
        h, w = frame.shape[:2]
        frame_area = float(w * h)
        blob = cv2.dnn.blobFromImage(
            frame,
            1.0 / 255.0,
            (config.YOLO_INPUT_SIZE, config.YOLO_INPUT_SIZE),
            swapRB=True,
            crop=False,
        )
        self._net.setInput(blob)
        outputs = self._net.forward(self._output_layers)

        boxes: List[List[int]] = []
        confidences: List[float] = []
        class_ids: List[int] = []

        for output in outputs:
            for det in output:
                scores = det[5:]
                class_id = int(np.argmax(scores))
                confidence = float(scores[class_id])
                if confidence >= config.DETECTION_CONFIDENCE:
                    cx = int(det[0] * w)
                    cy = int(det[1] * h)
                    bw = int(det[2] * w)
                    bh = int(det[3] * h)
                    x = max(0, int(cx - bw / 2))
                    y = max(0, int(cy - bh / 2))
                    boxes.append([x, y, bw, bh])
                    confidences.append(confidence)
                    class_ids.append(class_id)

        indices = cv2.dnn.NMSBoxes(
            boxes,
            confidences,
            config.DETECTION_CONFIDENCE,
            config.DETECTION_NMS_THRESHOLD,
        )

        detections: List[Detection] = []
        if len(indices) > 0:
            for idx in np.array(indices).flatten():
                x, y, bw, bh = boxes[idx]
                label = (
                    self._classes[class_ids[idx]]
                    if class_ids[idx] < len(self._classes)
                    else "object"
                )
                detections.append(
                    Detection(
                        label=label,
                        label_pt=CLASS_LABELS_PT.get(label, label.capitalize()),
                        confidence=confidences[idx],
                        box=(x, y, bw, bh),
                        center_x=(x + bw / 2.0) / w,
                        center_y=(y + bh / 2.0) / h,
                        area_ratio=(bw * bh) / frame_area,
                    )
                )

        detections.sort(key=lambda d: d.area_ratio, reverse=True)
        return detections

    def _detect_hog(self, frame: np.ndarray) -> List[Detection]:
        h, w = frame.shape[:2]
        frame_area = float(w * h)
        rects, weights = self._hog.detectMultiScale(
            frame, winStride=(8, 8), padding=(8, 8), scale=1.08
        )
        detections: List[Detection] = []
        for (x, y, bw, bh), weight in zip(rects, weights):
            conf = min(0.99, float(weight))
            if conf < 0.35:
                continue
            detections.append(
                Detection(
                    label="person",
                    label_pt="Pessoa",
                    confidence=conf,
                    box=(int(x), int(y), int(bw), int(bh)),
                    center_x=(x + bw / 2.0) / w,
                    center_y=(y + bh / 2.0) / h,
                    area_ratio=(bw * bh) / frame_area,
                )
            )
        return detections

    def reset_motion(self) -> None:
        self._prev_gray = None

    def detect_motion(self, frame: np.ndarray) -> Tuple[bool, int, List[Tuple[int, int, int, int]]]:
        """Detecta movimento comparando com o frame anterior (leve para Pi 3B+)."""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (15, 15), 0)

        if self._prev_gray is None or self._prev_gray.shape != gray.shape:
            self._prev_gray = gray
            return False, 0, []

        delta = cv2.absdiff(self._prev_gray, gray)
        thresh = cv2.threshold(delta, 25, 255, cv2.THRESH_BINARY)[1]
        thresh = cv2.dilate(thresh, None, iterations=2)
        contours, _ = cv2.findContours(
            thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )

        # Atualiza referência suavemente para adaptar a mudanças de iluminação
        self._prev_gray = cv2.addWeighted(self._prev_gray, 0.7, gray, 0.3, 0)

        boxes: List[Tuple[int, int, int, int]] = []
        total_area = 0
        for contour in contours:
            area = int(cv2.contourArea(contour))
            if area >= config.MOTION_MIN_AREA:
                total_area += area
                boxes.append(cv2.boundingRect(contour))

        return len(boxes) > 0, total_area, boxes

    def draw_overlay(
        self,
        frame: np.ndarray,
        detections: List[Detection],
        motion_boxes: List[Tuple[int, int, int, int]],
        mode: str,
        status_text: str,
        distance_cm: float,
        target_label: str = "",
    ) -> np.ndarray:
        """Desenha caixas de detecção, movimento e HUD no frame para o painel web."""
        out = frame.copy()
        h, w = out.shape[:2]

        # Caixas de movimento (modo sentinela)
        for mx, my, mw, mh in motion_boxes:
            cv2.rectangle(out, (mx, my), (mx + mw, my + mh), (0, 140, 255), 2)
            cv2.putText(
                out,
                "MOVIMENTO",
                (mx, max(18, my - 6)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.48,
                (0, 165, 255),
                1,
                cv2.LINE_AA,
            )

        # Caixas de objetos detectados
        for det in detections:
            x, y, bw, bh = det.box
            is_target = bool(target_label and det.label == target_label)
            color = (0, 255, 130) if is_target else (255, 200, 40)
            thickness = 3 if is_target else 2
            cv2.rectangle(out, (x, y), (x + bw, y + bh), color, thickness)
            text = f"{det.label_pt} {int(det.confidence * 100)}%"
            cv2.rectangle(out, (x, max(0, y - 20)), (x + len(text) * 8 + 10, y), color, -1)
            cv2.putText(
                out,
                text,
                (x + 4, max(14, y - 5)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                (15, 15, 20),
                1,
                cv2.LINE_AA,
            )

        # Barra superior HUD
        cv2.rectangle(out, (0, 0), (w, 30), (15, 20, 30), -1)
        dist_color = (80, 255, 120)
        if distance_cm <= config.OBSTACLE_STOP_CM:
            dist_color = (60, 70, 255)
        elif distance_cm <= config.OBSTACLE_CAUTION_CM:
            dist_color = (0, 210, 255)

        cv2.putText(
            out,
            f"MODO: {mode.upper()} | {status_text[:34]}",
            (8, 20),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.46,
            (235, 240, 250),
            1,
            cv2.LINE_AA,
        )
        cv2.putText(
            out,
            f"{distance_cm:.0f}cm",
            (w - 62, 20),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            dist_color,
            2,
            cv2.LINE_AA,
        )

        if self.backend == "hog-fallback":
            cv2.putText(
                out,
                "IA basica (rode download_models.py para 80 objetos)",
                (8, h - 10),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.4,
                (120, 200, 255),
                1,
                cv2.LINE_AA,
            )

        return out
