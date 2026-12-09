"""11.3 다른 프로세스 영향: LLM 생성 중 P2 추론 p95 증가율 (기준 20% 이하).

같은 입력·같은 부하로 baseline(LLM 없음)과 LLM 실행 중을 차례로 잰다.
usage: python -m tools.phase0_llm_impact
"""
from __future__ import annotations

import json
import threading
import time

import numpy as np
import psutil
import requests
import torch

from pilot.config import ROOT, section
from pilot.vision.rtdetr import BASE_MODEL_ID, Detector

N, WARMUP = 300, 20
PROMPT = "제조 라인의 습도 관리가 왜 중요한지 다섯 문단으로 자세히 설명해줘."


def run(det: Detector, imgs: list[np.ndarray]) -> list[float]:
    lat = []
    for i in range(WARMUP + N):
        t = time.perf_counter()
        det.predict(imgs[i % len(imgs)])
        torch.cuda.synchronize()
        if i >= WARMUP:
            lat.append((time.perf_counter() - t) * 1000)
    return lat


def llm_loop(stop: threading.Event, stats: dict) -> None:
    cfg = section("llm")
    while not stop.is_set():
        r = requests.post(f"{cfg['host']}/api/generate", timeout=cfg["timeout_s"], json={
            "model": cfg["model"], "prompt": PROMPT, "stream": False, "think": False,
            "options": {"num_thread": int(__import__("os").environ.get("NT", cfg["num_thread"])), "num_predict": 400}, "keep_alive": "5m"})
        r.raise_for_status()
        stats["calls"] = stats.get("calls", 0) + 1
        stats["eval_count"] = stats.get("eval_count", 0) + r.json().get("eval_count", 0)


def main() -> None:
    det = Detector(BASE_MODEL_ID, "cuda", 640)
    rng = np.random.default_rng(0)
    imgs = [rng.integers(0, 255, (1080, 1440, 3), dtype=np.uint8) for _ in range(8)]
    base = run(det, imgs)
    stop, stats = threading.Event(), {}
    th = threading.Thread(target=llm_loop, args=(stop, stats), daemon=True)
    th.start()
    time.sleep(15)                      # 모델 로드 후 생성이 진행 중인 상태에서 측정
    mem_peak = psutil.virtual_memory().used
    loaded = run(det, imgs)
    mem_peak = max(mem_peak, psutil.virtual_memory().used)
    stop.set()
    th.join(timeout=300)
    p95b, p95l = float(np.percentile(base, 95)), float(np.percentile(loaded, 95))
    r = {"baseline_p95_ms": p95b, "with_llm_p95_ms": p95l, "increase_pct": (p95l / p95b - 1) * 100,
         "pass_<=20pct": p95l <= p95b * 1.2, "llm_calls": stats, "ram_used_gib_peak": mem_peak / 2**30,
         "raw": {"baseline": base, "with_llm": loaded}}
    out = ROOT / "var" / "phase0" / "llm_impact.json"
    out.write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in r.items() if k != "raw"}, indent=1, ensure_ascii=False))
    requests.post(f"{section('llm')['host']}/api/generate",
                  json={"model": section("llm")["model"], "keep_alive": 0}, timeout=60)


if __name__ == "__main__":
    main()
