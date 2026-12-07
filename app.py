"""Servidor Flask do RASPCAR: streaming MJPEG, API de controle e painel web."""

from __future__ import annotations

import atexit
import logging
import time
from typing import Iterator

from dotenv import load_dotenv
from flask import Flask, Response, jsonify, render_template, request, send_from_directory

load_dotenv()

import config
from core.autonomy import RobotController
from core.wifi_manager import WifiManager
from vision.detector import SUGGESTED_TARGETS

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

app = Flask(__name__)
robot = RobotController()
wifi_manager = WifiManager()


def _video_generator() -> Iterator[bytes]:
    while True:
        frame_bytes = robot.get_latest_jpeg()
        if frame_bytes is not None:
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n"
            )
        time.sleep(0.05)


@app.route("/")
def index():
    return render_template("index.html", targets=SUGGESTED_TARGETS)


@app.route("/video_feed")
def video_feed():
    return Response(
        _video_generator(),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )


@app.route("/captures/<path:filename>")
def serve_capture(filename: str):
    return send_from_directory(config.CAPTURES_DIR, filename)


@app.route("/api/status", methods=["GET"])
def api_status():
    return jsonify(robot.get_telemetry())


@app.route("/api/mode", methods=["POST"])
def api_mode():
    data = request.get_json(silent=True) or {}
    mode = str(data.get("mode", "manual"))
    try:
        robot.set_mode(mode)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, "mode": robot.mode})


@app.route("/api/target", methods=["POST"])
def api_target():
    data = request.get_json(silent=True) or {}
    target = str(data.get("target", config.SEARCH_DEFAULT_TARGET))
    robot.set_target(target)
    return jsonify({"ok": True, "target": robot.target_label})


@app.route("/api/drive", methods=["POST"])
def api_drive():
    data = request.get_json(silent=True) or {}
    action = str(data.get("action", "stop"))
    robot.manual_command(action)
    return jsonify({"ok": True, "motors": robot.motors.get_state()})


@app.route("/api/options", methods=["POST"])
def api_options():
    data = request.get_json(silent=True) or {}
    robot.set_options(
        safety_brake=data.get("safety_brake"),
        patrol_enabled=data.get("patrol_enabled"),
        manual_speed=data.get("manual_speed"),
    )
    return jsonify({"ok": True})


@app.route("/api/sim_distance", methods=["POST"])
def api_sim_distance():
    data = request.get_json(silent=True) or {}
    if "distance_cm" in data:
        robot.ultrasonic.set_simulated_distance(float(data["distance_cm"]))
    return jsonify({"ok": True, "distance_cm": robot.ultrasonic.get_distance_cm()})


@app.route("/api/snapshot", methods=["POST"])
def api_snapshot():
    entry = robot.capture_manual_snapshot()
    if entry is None:
        return jsonify({"error": "Câmera indisponível"}), 503
    return jsonify({"ok": True, "alert": entry})


# ----------------------------------------------------------------------
# Configuração de Rede Wi-Fi Híbrida (/wifi)
# ----------------------------------------------------------------------
@app.route("/wifi")
def wifi_page():
    return render_template("wifi.html")


@app.route("/api/wifi/status", methods=["GET"])
def api_wifi_status():
    return jsonify(wifi_manager.get_status())


@app.route("/api/wifi/scan", methods=["GET"])
def api_wifi_scan():
    return jsonify({"networks": wifi_manager.scan_networks()})


@app.route("/api/wifi/save", methods=["POST"])
def api_wifi_save():
    data = request.get_json(silent=True) or {}
    result = wifi_manager.save_wifi(
        ssid=str(data.get("ssid", "")),
        password=str(data.get("password", "")),
    )
    status_code = 200 if result.get("ok") else 400
    return jsonify(result), status_code


@app.route("/api/wifi/hotspot", methods=["POST"])
def api_wifi_hotspot():
    data = request.get_json(silent=True) or {}
    result = wifi_manager.save_hotspot(
        ssid=str(data.get("ssid", "")),
        password=str(data.get("password", "")),
    )
    status_code = 200 if result.get("ok") else 400
    return jsonify(result), status_code


@app.route("/api/wifi/delete", methods=["POST"])
def api_wifi_delete():
    data = request.get_json(silent=True) or {}
    return jsonify(wifi_manager.delete_wifi(str(data.get("ssid", ""))))


@app.route("/api/wifi/reboot", methods=["POST"])
def api_wifi_reboot():
    return jsonify(wifi_manager.reboot_device())


def main() -> None:
    robot.start()
    atexit.register(robot.stop)
    app.run(host=config.WEB_HOST, port=config.WEB_PORT, threaded=True, use_reloader=False)


if __name__ == "__main__":
    main()
