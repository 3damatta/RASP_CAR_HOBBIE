"""Configurações centrais do projeto RASPCAR."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
MODELS_DIR = BASE_DIR / "models"
CAPTURES_DIR = BASE_DIR / "captures"
CAPTURES_DIR.mkdir(exist_ok=True)
MODELS_DIR.mkdir(exist_ok=True)

# ==============================================================================
# HARDWARE - PINOS BCM DO RASPBERRY PI 3B+
# ==============================================================================
# Ponte H L298N (Motor Esquerdo = A, Motor Direito = B)
MOTOR_LEFT_IN1 = int(os.getenv("MOTOR_LEFT_IN1", 17))   # Pino físico 11
MOTOR_LEFT_IN2 = int(os.getenv("MOTOR_LEFT_IN2", 27))   # Pino físico 13
MOTOR_LEFT_ENA = int(os.getenv("MOTOR_LEFT_ENA", 12))   # Pino físico 32 (PWM)

MOTOR_RIGHT_IN3 = int(os.getenv("MOTOR_RIGHT_IN3", 22)) # Pino físico 15
MOTOR_RIGHT_IN4 = int(os.getenv("MOTOR_RIGHT_IN4", 23)) # Pino físico 16
MOTOR_RIGHT_ENB = int(os.getenv("MOTOR_RIGHT_ENB", 13)) # Pino físico 33 (PWM)

# Sensor Ultrassônico HC-SR04 (ATENÇÃO: use divisor de tensão no ECHO: 5V -> 3.3V!)
ULTRASONIC_TRIG = int(os.getenv("ULTRASONIC_TRIG", 24)) # Pino físico 18
ULTRASONIC_ECHO = int(os.getenv("ULTRASONIC_ECHO", 25)) # Pino físico 22

# Ajuste fino de calibração das esteiras (0.5 a 1.0) caso uma puxe mais que a outra
LEFT_MOTOR_TRIM = float(os.getenv("LEFT_MOTOR_TRIM", 1.0))
RIGHT_MOTOR_TRIM = float(os.getenv("RIGHT_MOTOR_TRIM", 1.0))

# Modo simulação (True força modo simulado mesmo no Raspberry Pi)
SIMULATION_MODE = os.getenv("SIMULATION_MODE", "auto").lower()

# ==============================================================================
# CÂMERA E VISÃO COMPUTACIONAL
# ==============================================================================
CAMERA_INDEX = int(os.getenv("CAMERA_INDEX", 0))
FRAME_WIDTH = int(os.getenv("FRAME_WIDTH", 480))
FRAME_HEIGHT = int(os.getenv("FRAME_HEIGHT", 360))
CAMERA_FPS = int(os.getenv("CAMERA_FPS", 20))
JPEG_QUALITY = int(os.getenv("JPEG_QUALITY", 75))

# Detecção de objetos (YOLOv4-tiny via OpenCV DNN — otimizado para Pi 3B+)
YOLO_WEIGHTS = MODELS_DIR / "yolov4-tiny.weights"
YOLO_CFG = MODELS_DIR / "yolov4-tiny.cfg"
YOLO_NAMES = MODELS_DIR / "coco.names"
YOLO_INPUT_SIZE = int(os.getenv("YOLO_INPUT_SIZE", 320))
DETECTION_CONFIDENCE = float(os.getenv("DETECTION_CONFIDENCE", 0.45))
DETECTION_NMS_THRESHOLD = float(os.getenv("DETECTION_NMS_THRESHOLD", 0.4))
# Executa a IA a cada N frames para manter o streaming fluido no Pi 3B+
DETECTION_EVERY_N_FRAMES = int(os.getenv("DETECTION_EVERY_N_FRAMES", 3))

# ==============================================================================
# AUTONOMIA E SEGURANÇA
# ==============================================================================
# Distância mínima (cm) do ultrassônico para freio de emergência / desvio
OBSTACLE_STOP_CM = float(os.getenv("OBSTACLE_STOP_CM", 25.0))
OBSTACLE_CAUTION_CM = float(os.getenv("OBSTACLE_CAUTION_CM", 45.0))

# Parâmetros do modo Follow-Me (seguir pessoa)
FOLLOW_MIN_AREA_RATIO = 0.04   # Se a pessoa ocupar menos que isso, avança
FOLLOW_MAX_AREA_RATIO = 0.28   # Se ocupar mais que isso, já está perto o suficiente
FOLLOW_DEADZONE_X = 0.14       # Margem central (14% da largura) sem precisar girar
FOLLOW_SPEED = 0.60            # Velocidade base (0.0 a 1.0)
TURN_SPEED = 0.55              # Velocidade de giro das esteiras

# Parâmetros do modo Busca Ativa de Alvos
SEARCH_DEFAULT_TARGET = "bottle"
SEARCH_STOP_AREA_RATIO = 0.18  # Para quando o alvo estiver bem próximo
SEARCH_FORWARD_SPEED = 0.50
SEARCH_SPIN_SPEED = 0.48

# Parâmetros do modo Sentinela / Patrulha
MOTION_MIN_AREA = int(os.getenv("MOTION_MIN_AREA", 1800))
ALERT_COOLDOWN_SECONDS = int(os.getenv("ALERT_COOLDOWN_SECONDS", 15))
PATROL_ENABLED_DEFAULT = False  # Se True, faz pequenos giros periódicos; False = vigia parado

# ==============================================================================
# ALERTAS TELEGRAM (OPCIONAL)
# ==============================================================================
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()

# ==============================================================================
# SERVIDOR WEB
# ==============================================================================
WEB_HOST = os.getenv("WEB_HOST", "0.0.0.0")
WEB_PORT = int(os.getenv("WEB_PORT", 5000))
