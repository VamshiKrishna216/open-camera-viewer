from __future__ import annotations

import threading
import time
import uuid
from collections import deque
from pathlib import Path
from typing import Annotated
from urllib.parse import urlparse

import cv2
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field, model_validator

from ai import PerceptionEngine, face_blurrer
from discovery import discover_onvif
from onvif_control import cancel_pending, get_profiles, stream_for_profile

app = FastAPI(title="Open Camera Viewer")
ROOT = Path(__file__).resolve().parent
_ai_engine: PerceptionEngine | None = None
_ai_error: str | None = None
_ai_lock = threading.Lock()

_events: deque[dict] = deque(maxlen=250)
_event_lock = threading.Lock()


def engine_status() -> tuple[PerceptionEngine | None, str | None]:
    global _ai_engine, _ai_error
    with _ai_lock:
        if _ai_engine is not None:
            return _ai_engine, None
        if _ai_error is not None:
            return None, _ai_error
        try:
            _ai_engine = PerceptionEngine()
            return _ai_engine, None
        except Exception as error:
            _ai_error = str(error)
            return None, _ai_error


class CameraInput(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=80)]
    source: Annotated[str, Field(min_length=1, max_length=2048)]


class ZoneInput(BaseModel):
    x0: Annotated[float, Field(ge=0, le=1)]
    y0: Annotated[float, Field(ge=0, le=1)]
    x1: Annotated[float, Field(ge=0, le=1)]
    y1: Annotated[float, Field(ge=0, le=1)]

    @model_validator(mode="after")
    def has_area(self):
        if self.x1 <= self.x0 or self.y1 <= self.y0:
            raise ValueError("Zone must have positive width and height")
        return self


class OnvifProfilesInput(BaseModel):
    host: Annotated[str, Field(min_length=1, max_length=255)]
    port: Annotated[int, Field(ge=1, le=65535)]
    username: Annotated[str, Field(max_length=255)] = ""
    password: Annotated[str, Field(max_length=512)] = ""
    use_https: bool = False


class OnvifConnectInput(BaseModel):
    pending_id: Annotated[str, Field(min_length=36, max_length=36)]
    profile_token: Annotated[str, Field(min_length=1, max_length=512)]


class CameraSession:
    def __init__(self, camera_id: str, name: str, source: str) -> None:
        self.id = camera_id
        self.name = name
        self.source = source
        self.zone = (0.0, 0.0, 1.0, 1.0)
        self.running = True
        self.status = "connecting"
        self.latest_jpeg: bytes | None = None
        self.condition = threading.Condition()
        self.last_event: dict[str, float] = {}
        self.thread = threading.Thread(target=self._run, name=f"camera-{camera_id[:8]}", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.running = False
        with self.condition:
            self.condition.notify_all()
        if self.thread.is_alive():
            self.thread.join(timeout=2)

    def _record_event(self, label: str, confidence: float | None = None) -> None:
        now = time.time()
        if now - self.last_event.get(label, 0) < 20:
            return
        self.last_event[label] = now
        with _event_lock:
            _events.appendleft({
                "id": str(uuid.uuid4()),
                "camera_id": self.id,
                "camera": self.name,
                "kind": label,
                "confidence": confidence,
                "timestamp": now,
            })

    def _run(self) -> None:
        next_inference = 0.0
        last_inference: list[dict] = []
        engine: PerceptionEngine | None = None
        last_engine_check = 0.0
        while self.running:
            capture = cv2.VideoCapture(self.source, cv2.CAP_FFMPEG)
            if not capture.isOpened():
                self.status = "stream unavailable"
                capture.release()
                time.sleep(2)
                continue
            self.status = "live"
            while self.running:
                ok, frame = capture.read()
                if not ok:
                    self.status = "reconnecting"
                    break
                now = time.monotonic()
                output = frame
                if now >= next_inference:
                    if engine is None and now - last_engine_check >= 10:
                        engine, error = engine_status()
                        last_engine_check = now
                        if error:
                            self.status = "live · AI model not installed"
                    if engine is not None:
                        try:
                            last_inference, output, _face_count = engine.analyze(frame)
                            frame_height, frame_width = frame.shape[:2]
                            x0, y0, x1, y1 = self.zone
                            for detection in last_inference:
                                bx = (detection["box"][0] + detection["box"][2]) / 2 / frame_width
                                by = (detection["box"][1] + detection["box"][3]) / 2 / frame_height
                                if x0 <= bx <= x1 and y0 <= by <= y1:
                                    self._record_event(detection["label"], detection["confidence"])
                            self.status = "live · AI on"
                        except Exception:
                            self.status = "live · AI error"
                    next_inference = now + 0.7
                else:
                    for detection in last_inference:
                        x1, y1, x2, y2 = detection["box"]
                        color = (54, 218, 172) if detection["label"] == "person" else (64, 173, 255)
                        cv2.rectangle(output, (x1, y1), (x2, y2), color, 2)
                output = face_blurrer.blur(output)
                encoded, jpeg = cv2.imencode(".jpg", output, [cv2.IMWRITE_JPEG_QUALITY, 78])
                if encoded:
                    with self.condition:
                        self.latest_jpeg = jpeg.tobytes()
                        self.condition.notify_all()
            capture.release()
            if self.running:
                time.sleep(1)

    def frames(self):
        sequence = None
        while self.running:
            with self.condition:
                self.condition.wait_for(
                    lambda: not self.running or self.latest_jpeg is not None and self.latest_jpeg is not sequence,
                    timeout=2,
                )
                if not self.running:
                    break
                payload = self.latest_jpeg
                if payload is None or payload is sequence:
                    continue
                sequence = payload
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + payload + b"\r\n"


_cameras: dict[str, CameraSession] = {}
_cameras_lock = threading.RLock()


def public_camera(camera: CameraSession) -> dict:
    return {"id": camera.id, "name": camera.name, "status": camera.status, "zone": camera.zone}


@app.get("/")
def home() -> FileResponse:
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/static/{asset}")
def static_asset(asset: str) -> FileResponse:
    if asset not in {"app.js", "styles.css"}:
        raise HTTPException(status_code=404, detail="Asset not found")
    return FileResponse(ROOT / "static" / asset)


@app.get("/api/ai/status")
def ai_status() -> dict:
    model_dir = ROOT / "models" / "person-vehicle-bike-detection-2004"
    installed = (model_dir / "person-vehicle-bike-detection-2004.xml").is_file() and (model_dir / "person-vehicle-bike-detection-2004.bin").is_file()
    with _cameras_lock:
        active = any(camera.status.endswith("AI on") for camera in _cameras.values())
    return {"model_installed": installed, "active": active, "message": None if installed else "Install the optional OpenVINO model from models/README.md"}


@app.get("/api/discovery")
def onvif_discovery() -> dict:
    try:
        return {"devices": discover_onvif()}
    except OSError as error:
        raise HTTPException(status_code=503, detail="Local network discovery is unavailable on this network") from error


@app.post("/api/onvif/profiles")
def onvif_profiles(payload: OnvifProfilesInput) -> dict:
    try:
        pending_id, profiles = get_profiles(
            host=payload.host,
            port=payload.port,
            username=payload.username,
            password=payload.password,
            use_https=payload.use_https,
        )
        return {"pending_id": pending_id, "profiles": profiles}
    except Exception as error:
        raise HTTPException(status_code=502, detail="Could not read ONVIF stream profiles. Check the device address, ONVIF settings, and credentials.") from None


@app.post("/api/onvif/connect", status_code=201)
def connect_onvif_profile(payload: OnvifConnectInput) -> dict:
    try:
        source, profile_name, host = stream_for_profile(payload.pending_id, payload.profile_token)
    except ValueError as error:
        cancel_pending(payload.pending_id)
        raise HTTPException(status_code=400, detail=str(error)) from None
    except Exception as error:
        cancel_pending(payload.pending_id)
        raise HTTPException(status_code=502, detail="Could not retrieve this ONVIF stream URI.") from None
    camera_id = str(uuid.uuid4())
    camera = CameraSession(camera_id, f"{host} · {profile_name}", source)
    with _cameras_lock:
        _cameras[camera_id] = camera
    return public_camera(camera)


@app.delete("/api/onvif/pending/{pending_id}", status_code=204)
def cancel_onvif_pending(pending_id: str) -> None:
    cancel_pending(pending_id)


@app.get("/api/cameras")
def list_cameras() -> list[dict]:
    with _cameras_lock:
        return [public_camera(camera) for camera in _cameras.values()]


@app.post("/api/cameras", status_code=201)
def add_camera(payload: CameraInput) -> dict:
    source = payload.source.strip()
    parsed = urlparse(source)
    if parsed.scheme not in {"rtsp", "rtsps"} or not parsed.hostname:
        raise HTTPException(status_code=400, detail="Enter an RTSP or RTSPS stream URL")
    camera_id = str(uuid.uuid4())
    camera = CameraSession(camera_id, payload.name.strip(), source)
    with _cameras_lock:
        _cameras[camera_id] = camera
    return public_camera(camera)


@app.delete("/api/cameras/{camera_id}", status_code=204)
def remove_camera(camera_id: str) -> None:
    with _cameras_lock:
        camera = _cameras.pop(camera_id, None)
    if camera is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    camera.stop()


@app.put("/api/cameras/{camera_id}/zone")
def update_zone(camera_id: str, zone: ZoneInput) -> dict:
    with _cameras_lock:
        camera = _cameras.get(camera_id)
        if camera is None:
            raise HTTPException(status_code=404, detail="Camera not found")
        camera.zone = (zone.x0, zone.y0, zone.x1, zone.y1)
    return public_camera(camera)


@app.get("/api/events")
def list_events() -> list[dict]:
    with _event_lock:
        return list(_events)


@app.get("/api/cameras/{camera_id}/stream.mjpg")
def camera_stream(camera_id: str) -> StreamingResponse:
    with _cameras_lock:
        camera = _cameras.get(camera_id)
    if camera is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    return StreamingResponse(camera.frames(), media_type="multipart/x-mixed-replace; boundary=frame")

