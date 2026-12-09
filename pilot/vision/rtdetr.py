"""RT-DETR-R18 (HF Transformers 구현) 로드·전처리·추론.

전처리는 RTDetrImageProcessor 기본값과 같다: RGB, 640x640 resize, /255, 정규화 없음.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import torch
from transformers import RTDetrForObjectDetection

BASE_MODEL_ID = "PekingU/rtdetr_r18vd"


@dataclass(frozen=True)
class Detection:
    class_name: str
    score: float
    x1: float
    y1: float
    x2: float
    y2: float


class Detector:
    def __init__(self, model_path: str | Path, device: str = "cuda", input_size: int = 640):
        self.device = torch.device(device if torch.cuda.is_available() or device == "cpu" else "cpu")
        self.input_size = input_size
        self.model = RTDetrForObjectDetection.from_pretrained(str(model_path)).to(self.device).eval()
        self.id2label: dict[int, str] = {int(k): v for k, v in self.model.config.id2label.items()}

    @property
    def class_names(self) -> list[str]:
        return [self.id2label[i] for i in sorted(self.id2label)]

    def preprocess(self, bgr: np.ndarray) -> torch.Tensor:
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        rgb = cv2.resize(rgb, (self.input_size, self.input_size), interpolation=cv2.INTER_LINEAR)
        t = torch.from_numpy(rgb).to(self.device, non_blocking=True)
        return t.permute(2, 0, 1).unsqueeze(0).float().div_(255.0)

    @torch.inference_mode()
    def predict(self, bgr: np.ndarray, min_score: float = 0.05) -> list[Detection]:
        """원본 이미지 좌표계(px)의 검출 결과. min_score 미만은 버린다."""
        h, w = bgr.shape[:2]
        out = self.model(pixel_values=self.preprocess(bgr))
        logits = out.logits[0].sigmoid()                  # (queries, classes)
        boxes = out.pred_boxes[0]                         # (queries, 4) cx, cy, w, h 정규화
        scores, labels = logits.max(dim=-1)
        keep = scores >= min_score
        scores, labels, boxes = scores[keep], labels[keep], boxes[keep]
        cx, cy, bw, bh = boxes.unbind(-1)
        xyxy = torch.stack([(cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h], -1)
        xyxy = xyxy.clamp(min=0)
        xyxy[:, 0::2] = xyxy[:, 0::2].clamp(max=w)
        xyxy[:, 1::2] = xyxy[:, 1::2].clamp(max=h)
        return [Detection(self.id2label[int(c)], float(s), *map(float, b))
                for s, c, b in zip(scores.cpu(), labels.cpu(), xyxy.cpu())
                if b[2] > b[0] and b[3] > b[1]]
