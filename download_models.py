"""Baixa os arquivos leves do YOLOv4-tiny (COCO - 80 classes) para o Raspberry Pi 3B+."""

from pathlib import Path
import sys
import requests

import config

FILES = {
    "yolov4-tiny.weights": "https://github.com/AlexeyAB/darknet/releases/download/darknet_yolo_v4_pre/yolov4-tiny.weights",
    "yolov4-tiny.cfg": "https://raw.githubusercontent.com/AlexeyAB/darknet/master/cfg/yolov4-tiny.cfg",
    "coco.names": "https://raw.githubusercontent.com/AlexeyAB/darknet/master/data/coco.names",
}


def download_file(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 0:
        print(f"[OK] {dest.name} já existe ({dest.stat().st_size / (1024 * 1024):.2f} MB)")
        return

    print(f"[BAIXANDO] {dest.name} ...")
    with requests.get(url, stream=True, timeout=60) as resp:
        resp.raise_for_status()
        total = int(resp.headers.get("content-length", 0))
        downloaded = 0
        with open(dest, "wb") as f:
            for chunk in resp.iter_content(chunk_size=65536):
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total:
                        pct = (downloaded / total) * 100
                        sys.stdout.write(f"\r   {pct:5.1f}%")
                        sys.stdout.flush()
    print(f"\r[CONCLUÍDO] {dest.name} salvo em {dest}")


def main() -> None:
    config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    for filename, url in FILES.items():
        download_file(url, config.MODELS_DIR / filename)
    print("\nModelos prontos! Agora rode: python app.py")


if __name__ == "__main__":
    main()
