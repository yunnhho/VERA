"""Phase 0 실측 (설계서 11.1·11.2).

  infer : 상주 VRAM, 장당 지연(전처리 포함, warm-up 20 제외 500장), 처리량
  train : 640x640 배치 학습 1 epoch(합성 이미지·라벨) 최대 VRAM과 epoch 시간 → 전체 학습 시간 추정

결과는 var/phase0/*.json에 원시 값과 함께 남긴다.
usage: python -m tools.phase0_bench infer|train [--model PekingU/rtdetr_r18vd] [--batch 4] [--size 640]
"""
from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

import cv2
import numpy as np
import torch

from pilot.config import ROOT
from pilot.vision.rtdetr import BASE_MODEL_ID, Detector

OUT = ROOT / "var" / "phase0"
WARMUP, N_INFER = 20, 500


def pct(xs: list[float], p: float) -> float:
    return float(np.percentile(xs, p))


def load_images(folder: str | None) -> list[np.ndarray]:
    """폴더가 있으면 실제 이미지(12장 검수), 없으면 Phase 0의 무작위 1440x1080 8장."""
    if not folder:
        rng = np.random.default_rng(0)
        return [rng.integers(0, 255, (1080, 1440, 3), dtype=np.uint8) for _ in range(8)]
    files = sorted(f for f in Path(folder).iterdir() if f.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp"})
    return [cv2.imdecode(np.fromfile(str(f), np.uint8), cv2.IMREAD_COLOR) for f in files]


def bench_infer(model: str, size: int, images: str | None = None) -> dict:
    torch.cuda.reset_peak_memory_stats()
    base = torch.cuda.memory_allocated()
    t0 = time.perf_counter()
    det = Detector(model, "cuda", size)
    load_s = time.perf_counter() - t0
    imgs = load_images(images)
    lat = []
    for i in range(WARMUP + N_INFER):
        t = time.perf_counter()
        det.predict(imgs[i % len(imgs)])
        torch.cuda.synchronize()
        if i >= WARMUP:
            lat.append((time.perf_counter() - t) * 1000)
    reserved = torch.cuda.max_memory_reserved() / 2**20
    return {
        "model": model, "input_size": size, "images": images or "random 1440x1080 x8", "n_distinct": len(imgs), "load_s": round(load_s, 2), "n": N_INFER,
        "latency_ms": {"p50": pct(lat, 50), "p95": pct(lat, 95), "p99": pct(lat, 99), "max": max(lat),
                       "mean": statistics.mean(lat)},
        "throughput_per_s": 1000 / statistics.mean(lat),
        "vram_peak_reserved_mib": reserved,
        "vram_allocated_mib": (torch.cuda.max_memory_allocated() - base) / 2**20,
        "criteria": {"vram_mib<=1536": reserved <= 1536, "p95_ms<=300": pct(lat, 95) <= 300,
                     "throughput>=2": 1000 / statistics.mean(lat) >= 2},
        "raw_latency_ms": lat,
    }


def bench_train(model: str, size: int, batch: int, n_images: int, amp: bool) -> dict:
    from transformers import RTDetrForObjectDetection

    labels = {i: f"c{i}" for i in range(6)}
    m = RTDetrForObjectDetection.from_pretrained(
        model, id2label=labels, label2id={v: k for k, v in labels.items()},
        ignore_mismatched_sizes=True).cuda().train()
    opt = torch.optim.AdamW(m.parameters(), lr=1e-4, weight_decay=1e-4)
    scaler = torch.amp.GradScaler("cuda", enabled=amp)
    torch.cuda.reset_peak_memory_stats()
    g = torch.Generator().manual_seed(0)
    steps = n_images // batch
    t0 = time.perf_counter()
    for _ in range(steps):
        x = torch.rand(batch, 3, size, size, generator=g).cuda()
        tg = []
        for _ in range(batch):
            k = int(torch.randint(1, 4, (1,), generator=g))
            c = torch.rand(k, 2, generator=g) * 0.6 + 0.2
            wh = torch.rand(k, 2, generator=g) * 0.2 + 0.05
            tg.append({"class_labels": torch.randint(0, 6, (k,), generator=g).cuda(),
                       "boxes": torch.cat([c, wh], 1).cuda()})
        with torch.autocast("cuda", dtype=torch.float16, enabled=amp):
            loss = m(pixel_values=x, labels=tg).loss
        opt.zero_grad(set_to_none=True)
        scaler.scale(loss).backward()
        scaler.unscale_(opt)
        torch.nn.utils.clip_grad_norm_(m.parameters(), 0.1)   # RT-DETR 기본 clip_max_norm
        scaler.step(opt)
        scaler.update()
    torch.cuda.synchronize()
    epoch_s = time.perf_counter() - t0
    peak = torch.cuda.max_memory_reserved() / 2**20
    return {
        "model": model, "input_size": size, "images": images or "random 1440x1080 x8", "n_distinct": len(imgs), "batch": batch, "amp": amp, "n_images": n_images,
        "epoch_s": epoch_s, "vram_peak_reserved_mib": peak,
        "estimate_hours_for_epochs": {e: epoch_s * e / 3600 for e in (30, 50, 72, 100)},
        "criteria": {"vram_mib<=3584": peak <= 3584, "epoch_completed_without_oom": True},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["infer", "train"])
    ap.add_argument("--model", default=BASE_MODEL_ID)
    ap.add_argument("--size", type=int, default=640)
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--n-images", type=int, default=1000)
    ap.add_argument("--no-amp", action="store_true")
    ap.add_argument("--images", help="infer: 실제 이미지 폴더 (12장 검수)")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        r = bench_infer(a.model, a.size, a.images) if a.mode == "infer" else \
            bench_train(a.model, a.size, a.batch, a.n_images, not a.no_amp)
    except torch.OutOfMemoryError as e:
        r = {"mode": a.mode, "size": a.size, "batch": a.batch, "oom": True, "error": str(e)[:300]}
    r["gpu"] = torch.cuda.get_device_name(0)
    r["torch"] = torch.__version__
    name = f"{a.mode}_{a.size}_b{a.batch}{'_noamp' if a.no_amp else ''}{a.tag}.json"
    (OUT / name).write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in r.items() if k != "raw_latency_ms"}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
