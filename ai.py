from __future__ import annotations

import threading
from pathlib import Path

import cv2
import numpy as np
from openvino import Core

MODEL_DIR = Path(__file__).resolve().parent / "models" / "person-vehicle-bike-detection-2004"
MODEL_XML = MODEL_DIR / "person-vehicle-bike-detection-2004.xml"


class FaceBlurrer:
    def __init__(self) -> None:
        self.cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        if self.cascade.empty():
            raise RuntimeError("OpenCV face detection data could not be loaded")

    def blur(self, frame: np.ndarray) -> np.ndarray:
        output = frame.copy()
        gray = cv2.cvtColor(output, cv2.COLOR_BGR2GRAY)
        faces = self.cascade.detectMultiScale(gray, scaleFactor=1.12, minNeighbors=5, minSize=(24, 24))
        for x, y, width, height in faces:
            x2, y2 = min(output.shape[1], x + width), min(output.shape[0], y + height)
            roi = output[y:y2, x:x2]
            if roi.size:
                output[y:y2, x:x2] = cv2.GaussianBlur(roi, (31, 31), 0)
        return output


class PerceptionEngine:
    """Local person, vehicle, bike, and face detector with no identity matching."""

    def __init__(self) -> None:
        if not MODEL_XML.is_file():
            raise FileNotFoundError(f"AI model is missing: {MODEL_XML}")
        self.core = Core()
        self.model = self.core.read_model(MODEL_XML)
        self.compiled = self.core.compile_model(self.model, "CPU")
        self.input_port = self.compiled.input(0)
        self.boxes_port = next(port for port in self.compiled.outputs if "box" in port.get_any_name().lower())
        self.labels_port = next(port for port in self.compiled.outputs if "label" in port.get_any_name().lower())
        self.infer_lock = threading.Lock()

    def analyze(self, frame: np.ndarray, threshold: float = 0.45) -> tuple[list[dict], np.ndarray, int]:
        height, width = frame.shape[:2]
        resized = cv2.resize(frame, (448, 256), interpolation=cv2.INTER_LINEAR)
        tensor = np.transpose(resized, (2, 0, 1))[None, ...].astype(np.float32)
        with self.infer_lock:
            result = self.compiled({self.input_port: tensor})
        boxes = np.asarray(result[self.boxes_port]).reshape(-1, 5)
        labels = np.asarray(result[self.labels_port]).reshape(-1)
        detections: list[dict] = []
        for box, label_value in zip(boxes, labels, strict=False):
            label = int(label_value)
            if label not in {0, 1, 2} or float(box[4]) < threshold:
                continue
            x1, y1, x2, y2 = map(float, box[:4])
            if max(abs(x1), abs(y1), abs(x2), abs(y2)) <= 2:
                x1, x2 = x1 * width, x2 * width
                y1, y2 = y1 * height, y2 * height
            else:
                x1, x2 = x1 * width / 448, x2 * width / 448
                y1, y2 = y1 * height / 256, y2 * height / 256
            name = {0: "vehicle", 1: "person", 2: "bike"}[label]
            detections.append({
                "label": name,
                "confidence": round(float(box[4]), 3),
                "box": [max(0, int(x1)), max(0, int(y1)), min(width - 1, int(x2)), min(height - 1, int(y2))],
            })

        output = frame.copy()
        for detection in detections:
            x1, y1, x2, y2 = detection["box"]
            color = (54, 218, 172) if detection["label"] == "person" else (64, 173, 255)
            cv2.rectangle(output, (x1, y1), (x2, y2), color, 2)
            label_text = f'{detection["label"]} {detection["confidence"]:.0%}'
            cv2.putText(output, label_text, (x1, max(19, y1 - 7)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
        return detections, output, 0


face_blurrer = FaceBlurrer()
