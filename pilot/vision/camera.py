"""카메라 추상화와 이미지 품질 검사 (설계서 4.1 5·6항)."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

import cv2
import numpy as np

log = logging.getLogger("camera")
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".bmp"}


class CameraError(Exception):
    code = "CAM_DISCONNECTED"


class CamTimeout(CameraError):
    code = "CAM_TIMEOUT"


class CamDisconnected(CameraError):
    code = "CAM_DISCONNECTED"


class EmptyFrame(CameraError):
    code = "EMPTY_FRAME"


class CorruptImage(CameraError):
    code = "CORRUPT_IMAGE"


class Camera(Protocol):
    def open(self) -> None: ...
    def grab(self) -> tuple[np.ndarray, datetime]:
        """(BGR 프레임, PC가 프레임을 받은 UTC 시각)."""
    def close(self) -> None: ...
    def describe(self) -> dict:
        """camera_config 등록용: device_id, width, height, fps."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


class FolderCamera:
    """폴더의 이미지를 순환하며 돌려준다. 시연·장애 주입용.

    delay_s: grab 지연 주입. timeout_s보다 길면 CAM_TIMEOUT.
    폴더가 없으면 CAM_DISCONNECTED, 0바이트 파일은 EMPTY_FRAME, 디코딩 실패는 CORRUPT_IMAGE.
    """

    def __init__(self, folder: str | Path, delay_s: float = 0.0, timeout_s: float = 5.0):
        self.folder = Path(folder)
        self.delay_s = delay_s
        self.timeout_s = timeout_s
        self._idx = 0

    def _files(self) -> list[Path]:
        if not self.folder.is_dir():
            raise CamDisconnected(f"폴더 없음: {self.folder}")
        files = sorted(p for p in self.folder.iterdir() if p.suffix.lower() in IMAGE_EXT)
        if not files:
            raise CamDisconnected(f"이미지 없음: {self.folder}")
        return files

    def open(self) -> None:
        self._files()

    def grab(self) -> tuple[np.ndarray, datetime]:
        files = self._files()
        if self.delay_s > self.timeout_s:
            time.sleep(self.timeout_s)
            raise CamTimeout(f"{self.timeout_s}s 안에 프레임 없음")
        if self.delay_s > 0:
            time.sleep(self.delay_s)
        path = files[self._idx % len(files)]
        self._idx += 1
        data = np.fromfile(str(path), dtype=np.uint8)
        if data.size == 0:
            raise EmptyFrame(str(path))
        frame = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if frame is None:
            raise CorruptImage(str(path))
        return frame, _now()

    def describe(self) -> dict:
        h, w = cv2.imdecode(np.fromfile(str(self._files()[0]), dtype=np.uint8), cv2.IMREAD_COLOR).shape[:2]
        return {"device_id": f"folder:{self.folder}", "width": w, "height": h, "fps": 1.0}

    def close(self) -> None:
        pass


class OpenCVCamera:
    def __init__(self, device: int = 0, timeout_s: float = 5.0):
        self.device = device
        self.timeout_s = timeout_s
        self._cap: cv2.VideoCapture | None = None

    def open(self) -> None:
        self._cap = cv2.VideoCapture(self.device, cv2.CAP_DSHOW)
        if not self._cap.isOpened():
            self._cap.release()
            self._cap = None
            raise CamDisconnected(f"카메라 {self.device} 열기 실패")

    def grab(self) -> tuple[np.ndarray, datetime]:
        if self._cap is None:
            raise CamDisconnected("카메라가 열려 있지 않음")
        t0 = time.monotonic()
        while True:
            ok, frame = self._cap.read()
            if ok and frame is not None:
                if frame.size == 0:
                    raise EmptyFrame("빈 프레임")
                return frame, _now()
            if not self._cap.isOpened():
                raise CamDisconnected("카메라 연결 끊김")
            if time.monotonic() - t0 > self.timeout_s:
                raise CamTimeout(f"{self.timeout_s}s 안에 프레임 없음")
            time.sleep(0.02)

    def describe(self) -> dict:
        cap = self._cap
        return {"device_id": f"opencv:{self.device}", "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
                "fps": float(cap.get(cv2.CAP_PROP_FPS) or 30.0)}

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None


def make_camera(cfg: dict, delay_s: float = 0.0) -> Camera:
    if cfg["camera_kind"] == "opencv":
        return OpenCVCamera(cfg["camera_device"])
    return FolderCamera(cfg["camera_folder"], delay_s=delay_s)


@dataclass(frozen=True)
class Quality:
    brightness: float
    blur_score: float
    ok: bool
    reason: str | None = None


def check_quality(frame: np.ndarray, cfg: dict) -> Quality:
    """밝기 평균과 Laplacian 분산이 [min,max]/min 안이어야 통과."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    brightness = float(gray.mean())
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    reason = None
    if brightness < cfg["min_brightness"]:
        reason = "TOO_DARK"
    elif brightness > cfg["max_brightness"]:
        reason = "TOO_BRIGHT"
    elif blur < cfg["min_blur"]:
        reason = "BLURRY"
    return Quality(brightness, blur, reason is None, reason)
