"""RT-DETR-R18 파인튜닝·평가·임계값 등록.

  python -m pilot.vision.train --manifest <split_manifest_id> [--epochs N] [--max-steps N]
  python -m pilot.vision.train evaluate --model-id X --split test
  python -m pilot.vision.train thresholds --model-id X --created-by NAME --reason TEXT [--ng 0.5 --review 0.3]
fp32 전용 (AMP 는 이 GPU 에서 NaN). grad clip 0.1, AdamW.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import math
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
from pycocotools.coco import COCO
from pycocotools.cocoeval import COCOeval
from torch.utils.data import DataLoader
from transformers import RTDetrForObjectDetection

from pilot import db
from pilot.config import ROOT, section
from pilot.vision.dataset import SPLITS, VisionDataset, collate, load_manifest, sha256_file
from pilot.vision.judge import CRITICAL, NG, NORMAL, REVIEW, Rule, judge_image
from pilot.vision.rtdetr import BASE_MODEL_ID, Detection

log = logging.getLogger("vision.train")
GRAD_CLIP = 0.1
MIN_SAMPLES, MIN_OBJECTS = 10, 30
ACCEPT = {"recall": 0.90, "precision": 0.80, "class_ap50": 0.60}
PREPROCESS = {"color": "RGB", "resize": [640, 640], "scale": "1/255", "normalize": None}


def _device() -> torch.device:
    return torch.device(section("vision")["device"] if torch.cuda.is_available() else "cpu")


# ------------------------------------------------------------ inference / metrics
@torch.inference_mode()
def predict_dataset(model, ds: VisionDataset, device, min_score: float = 0.001,
                    batch: int = 8) -> dict[str, list[Detection]]:
    """image_id -> 검출 (원본 px). Detector.predict 와 같은 후처리 (query 별 최대 class)."""
    model.eval()
    out: dict[str, list[Detection]] = {}
    names = ds.classes
    for b in DataLoader(ds, batch_size=batch, collate_fn=collate):
        res = model(pixel_values=b["pixel_values"].to(device))
        probs = res.logits.sigmoid()
        for k, iid in enumerate(b["image_ids"]):
            h, w = b["orig_sizes"][k]
            scores, labels = probs[k].max(-1)
            keep = scores >= min_score
            cx, cy, bw, bh = res.pred_boxes[k][keep].unbind(-1)
            xyxy = torch.stack([(cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h], -1)
            xyxy[:, 0::2] = xyxy[:, 0::2].clamp(0, w)
            xyxy[:, 1::2] = xyxy[:, 1::2].clamp(0, h)
            out[iid] = [Detection(names[int(c)], float(s), *map(float, bx))
                        for s, c, bx in zip(scores[keep].cpu(), labels[keep].cpu(), xyxy.cpu())
                        if bx[2] > bx[0] and bx[3] > bx[1]]
    return out


def coco_ap50(ds: VisionDataset, preds: dict[str, list[Detection]]) -> dict:
    """전체·class별 AP50 (IoU 0.5, pycocotools)."""
    cid = {n: i + 1 for i, n in enumerate(ds.classes)}
    iids = {im["image_id"]: i for i, im in enumerate(ds.images)}
    gt = {"images": [{"id": iids[im["image_id"]], "width": im["width"], "height": im["height"]}
                     for im in ds.images],
          "categories": [{"id": c, "name": n} for n, c in cid.items()], "annotations": []}
    for im in ds.images:
        for a in ds.anns[im["image_id"]]:
            gt["annotations"].append({"id": len(gt["annotations"]) + 1, "image_id": iids[im["image_id"]],
                                      "category_id": a["category_id"] + 1, "bbox": a["bbox"],
                                      "area": a["bbox"][2] * a["bbox"][3], "iscrowd": 0})
    dets = [{"image_id": iids[i], "category_id": cid[d.class_name], "score": d.score,
             "bbox": [d.x1, d.y1, d.x2 - d.x1, d.y2 - d.y1]} for i, ds_ in preds.items() for d in ds_]
    zero = {"ap50": 0.0, "per_class_ap50": {n: 0.0 for n in ds.classes}}
    if not gt["annotations"] or not dets:
        return zero
    api = COCO()
    api.dataset = gt
    api.createIndex()
    ev = COCOeval(api, api.loadRes(dets), "bbox")
    ev.params.iouThrs = np.array([0.5])
    ev.evaluate(); ev.accumulate(); ev.summarize()
    prec = ev.eval["precision"][0, :, :, 0, 2]          # (recall, class)
    per = {}
    for k, n in enumerate(ds.classes):
        col = prec[:, k][prec[:, k] > -1]
        per[n] = float(col.mean()) if col.size else float("nan")
    valid = [v for v in per.values() if not math.isnan(v)]
    return {"ap50": float(np.mean(valid)) if valid else 0.0, "per_class_ap50": per}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


# ------------------------------------------------------------ registry helpers
def git_commit() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout.strip()


def env_hash() -> str:
    out = subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True, text=True,
                         check=True).stdout
    return hashlib.sha256(out.encode()).hexdigest()


def _model_row(model_id: str) -> dict:
    with db.tx() as conn:
        row = conn.execute("SELECT * FROM model_registry WHERE model_id = %s", (model_id,)).fetchone()
    if row is None:
        raise SystemExit(f"model_registry 없음: {model_id}")
    return row


def _insert_eval(model_id: str, split: str, metrics: dict) -> None:
    with db.tx() as conn:
        conn.execute("INSERT INTO model_evaluation (model_id, split, metrics) VALUES (%s,%s,%s::jsonb)",
                     (model_id, split, json.dumps(metrics)))


# ------------------------------------------------------------ train
def train(manifest_id: str, epochs: int | None, max_steps: int | None) -> str:
    cfg = section("train")
    if cfg.get("amp"):
        raise SystemExit("AMP 는 이 GPU 에서 NaN 을 만든다 (config [train] amp=false 여야 함)")
    epochs = epochs or cfg["epochs"]
    manifest, ws = load_manifest(manifest_id)
    train_ds = VisionDataset(ws, manifest, "train", augment=True)
    val_ds = VisionDataset(ws, manifest, "val")
    classes = train_ds.classes
    device = _device()
    model = RTDetrForObjectDetection.from_pretrained(
        BASE_MODEL_ID, num_labels=len(classes), id2label=dict(enumerate(classes)),
        label2id={c: i for i, c in enumerate(classes)}, ignore_mismatched_sizes=True).to(device)
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=cfg["lr"], weight_decay=1e-4)
    model_id = "rtdetr-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out_dir = Path(section("vision")["model_dir"]) / model_id
    loader = DataLoader(train_ds, batch_size=cfg["batch"], shuffle=True, collate_fn=collate, drop_last=True)
    best, best_epoch, step, accum = -1.0, -1, 0, cfg["grad_accum"]
    val_metrics: dict = {}
    for epoch in range(epochs):
        model.train()
        t0, losses = time.time(), []
        for i, b in enumerate(loader):
            labels = [{k: v.to(device) for k, v in lab.items()} for lab in b["labels"]]
            loss = model(pixel_values=b["pixel_values"].to(device), labels=labels).loss
            if not torch.isfinite(loss):
                log.warning("비유한 loss, 스텝 건너뜀 (epoch %d iter %d)", epoch, i)
                opt.zero_grad(set_to_none=True)
                continue
            (loss / accum).backward()
            losses.append(float(loss))
            if (i + 1) % accum == 0:
                torch.nn.utils.clip_grad_norm_(model.parameters(), GRAD_CLIP)
                opt.step(); opt.zero_grad(set_to_none=True)
            step += 1
            if max_steps and step >= max_steps:
                break
        m = coco_ap50(val_ds, predict_dataset(model, val_ds, device))
        log.info("epoch %d loss=%.4f val_AP50=%.4f %.0fs vram_peak=%.2fGB", epoch,
                 float(np.mean(losses)) if losses else float("nan"), m["ap50"], time.time() - t0,
                 torch.cuda.max_memory_allocated() / 1e9 if device.type == "cuda" else 0)
        if m["ap50"] > best:
            best, best_epoch, val_metrics = m["ap50"], epoch, {**m, "epoch": epoch}
            model.save_pretrained(out_dir)
        if max_steps and step >= max_steps:
            break
    params = {"epochs": epochs, "batch": cfg["batch"], "grad_accum": accum, "lr": cfg["lr"], "optimizer": "AdamW",
              "grad_clip": GRAD_CLIP, "amp": False, "max_steps": max_steps, "steps_run": step,
              "best_epoch": best_epoch, "base_model": BASE_MODEL_ID, "seed": manifest["seed"]}
    return register(model_id, out_dir, manifest_id, classes, params, val_metrics)


def register(model_id: str, out_dir: Path, manifest_id: str, classes: list[str], params: dict,
             val_metrics: dict) -> str:
    sha = sha256_file(out_dir / "model.safetensors")
    with db.tx() as conn:
        conn.execute("""INSERT INTO model_registry (model_id, model_type, artifact_path, artifact_sha256, class_map,
                        preprocess, params, split_manifest_id, code_commit, env_hash)
                        VALUES (%s,'RTDETR',%s,%s,%s::jsonb,%s::jsonb,%s::jsonb,%s,%s,%s)""",
                     (model_id, str(out_dir), sha, json.dumps(dict(enumerate(classes))), json.dumps(PREPROCESS),
                      json.dumps(params), manifest_id, git_commit(), env_hash()))
    _insert_eval(model_id, "val", val_metrics)
    log.info("모델 등록: %s sha256=%s val_AP50=%.4f", model_id, sha, val_metrics.get("ap50", float("nan")))
    return model_id


def register_saved(out_dir: Path, manifest_id: str, params: dict) -> str:
    """학습은 끝났으나 등록이 실패한 저장 가중치를 등록한다. val 지표는 저장된 모델로 다시 잰다."""
    manifest, ws = load_manifest(manifest_id)
    val_ds = VisionDataset(ws, manifest, "val")
    device = _device()
    model = RTDetrForObjectDetection.from_pretrained(out_dir).to(device)
    m = coco_ap50(val_ds, predict_dataset(model, val_ds, device))
    return register(out_dir.name, out_dir, manifest_id, val_ds.classes, {**params, "registered_late": True},
                    {**m, "epoch": params.get("best_epoch")})


# ------------------------------------------------------------ evaluate
def _latest_rules(model_id: str) -> tuple[int, dict[str, Rule]]:
    with db.tx() as conn:
        ts = conn.execute("SELECT threshold_set_id FROM threshold_set WHERE model_id = %s "
                          "ORDER BY valid_from DESC, threshold_set_id DESC LIMIT 1", (model_id,)).fetchone()
        if ts is None:
            raise SystemExit(f"{model_id}: threshold_set 없음 (thresholds 서브커맨드로 먼저 등록)")
        rows = conn.execute("SELECT * FROM threshold_rule WHERE threshold_set_id = %s",
                            (ts["threshold_set_id"],)).fetchall()
    return ts["threshold_set_id"], {r["class_name"]: Rule(float(r["ng_th"]), float(r["review_th"]), r["severity"])
                                    for r in rows}


def _image_level(ds: VisionDataset, preds, rules) -> dict:
    tp = fp = fn = tn = review = 0
    for im in ds.images:
        verdict, _ = judge_image(preds[im["image_id"]], rules)
        gt_ng = bool(ds.anns[im["image_id"]])
        review += verdict == REVIEW
        tp += verdict == NG and gt_ng
        fp += verdict == NG and not gt_ng
        fn += verdict != NG and gt_ng
        tn += verdict != NG and not gt_ng
    rec_k, rec_n, pre_k, pre_n = tp, tp + fn, tp, tp + fp
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "review_images": review,
            "recall": rec_k / rec_n if rec_n else None, "recall_ci95": wilson(rec_k, rec_n),
            "precision": pre_k / pre_n if pre_n else None, "precision_ci95": wilson(pre_k, pre_n)}


def evaluate(model_id: str, split: str) -> dict:
    row = _model_row(model_id)
    manifest, ws = load_manifest(row["split_manifest_id"])
    ds = VisionDataset(ws, manifest, split)
    ts_id, rules = _latest_rules(model_id)
    model = RTDetrForObjectDetection.from_pretrained(row["artifact_path"]).to(_device())
    preds = predict_dataset(model, ds, _device())
    ap = coco_ap50(ds, preds)
    img = _image_level(ds, preds, rules)
    per_class = {}
    for k, name in enumerate(ds.classes):
        objs = [a for im in ds.images for a in ds.anns[im["image_id"]] if a["category_id"] == k]
        samples = {im["sample_id"] for im in ds.images if any(a["category_id"] == k for a in ds.anns[im["image_id"]])}
        per_class[name] = {"ap50": ap["per_class_ap50"][name], "samples": len(samples), "objects": len(objs),
                           "below_min": len(samples) < MIN_SAMPLES or len(objs) < MIN_OBJECTS}
    judged = [c for c in per_class.values() if not c["below_min"]]
    passed = {"recall": img["recall"] is not None and img["recall"] >= ACCEPT["recall"],
              "precision": img["precision"] is not None and img["precision"] >= ACCEPT["precision"],
              "class_ap50": all(c["ap50"] >= ACCEPT["class_ap50"] for c in judged)}
    metrics = {"split": split, "threshold_set_id": ts_id, "n_images": len(ds), "image_level": img,
               "ap50": ap["ap50"], "per_class": per_class, "judged_classes": len(judged),
               "accept": {**ACCEPT, "min_samples": MIN_SAMPLES, "min_objects": MIN_OBJECTS},
               "passed": passed, "note": "실물 더미 샘플 내 기능 검증"}
    _insert_eval(model_id, split, metrics)
    log.info("평가(%s) %s", split, json.dumps(metrics, ensure_ascii=False, default=str))
    return metrics


# ------------------------------------------------------------ thresholds
def make_thresholds(model_id: str, created_by: str, reason: str, ng: float, review: float,
                    critical: list[str]) -> int:
    row = _model_row(model_id)
    classes = list(row["class_map"].values())
    unknown = set(critical) - set(classes)
    if unknown:
        raise SystemExit(f"모델에 없는 class: {sorted(unknown)}")
    version = f"th-{model_id}-{datetime.now(timezone.utc):%Y%m%d%H%M%S}"
    with db.tx() as conn:
        tid = conn.execute("""INSERT INTO threshold_set (version, model_id, created_by, reason)
                              VALUES (%s,%s,%s,%s) RETURNING threshold_set_id""",
                           (version, model_id, created_by, reason)).fetchone()["threshold_set_id"]
        for c in classes:
            conn.execute("INSERT INTO threshold_rule VALUES (%s,%s,%s,%s,%s)",
                         (tid, c, ng, review, CRITICAL if c in critical else NORMAL))
    log.info("threshold_set %s (%d) classes=%s ng=%s review=%s", version, tid, classes, ng, review)
    return tid


def pick_threshold(curve: list[tuple[float, float | None]], min_recall: float) -> float:
    """recall 기준을 만족하는 가장 높은 ng_th (높을수록 오검출이 준다). 없으면 recall이 가장 높은 값."""
    ok = [th for th, rec in curve if rec is not None and rec >= min_recall]
    if ok:
        return max(ok)
    return max(curve, key=lambda x: (x[1] or 0, -x[0]))[0]


def tune_thresholds(model_id: str, created_by: str, min_recall: float = ACCEPT["recall"]) -> int:
    """val 세트에서 이미지 단위 NG Recall 우선으로 공통 ng_th를 고른다 (설계서 7장: val로 임계값 선정)."""
    row = _model_row(model_id)
    manifest, ws = load_manifest(row["split_manifest_id"])
    ds = VisionDataset(ws, manifest, "val")
    model = RTDetrForObjectDetection.from_pretrained(row["artifact_path"]).to(_device())
    preds = predict_dataset(model, ds, _device())
    classes = list(row["class_map"].values())
    curve = []
    for th in [round(0.20 + 0.05 * i, 2) for i in range(13)]:          # 0.20 ~ 0.80
        rules = {c: Rule(th, max(0.10, round(th - 0.15, 2)), NORMAL) for c in classes}
        curve.append((th, _image_level(ds, preds, rules)["recall"]))
    ng = pick_threshold(curve, min_recall)
    reason = f"val 이미지 단위 recall 우선 선정 (min_recall={min_recall}, curve={curve})"
    return make_thresholds(model_id, created_by, reason, ng, max(0.10, round(ng - 0.15, 2)), [])


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    argv = sys.argv[1:] if argv is None else argv
    ap = argparse.ArgumentParser(prog="pilot.vision.train")
    if argv and argv[0] == "evaluate":
        ap.add_argument("cmd"); ap.add_argument("--model-id", required=True)
        ap.add_argument("--split", default="test", choices=SPLITS)
        a = ap.parse_args(argv)
        evaluate(a.model_id, a.split)
    elif argv and argv[0] == "tune":
        ap.add_argument("cmd"); ap.add_argument("--model-id", required=True)
        ap.add_argument("--created-by", required=True)
        a = ap.parse_args(argv)
        tune_thresholds(a.model_id, a.created_by)
    elif argv and argv[0] == "thresholds":
        ap.add_argument("cmd"); ap.add_argument("--model-id", required=True)
        ap.add_argument("--created-by", required=True); ap.add_argument("--reason", required=True)
        ap.add_argument("--ng", type=float, default=0.5); ap.add_argument("--review", type=float, default=0.3)
        ap.add_argument("--critical", default="", help="쉼표로 구분한 CRITICAL class")
        a = ap.parse_args(argv)
        make_thresholds(a.model_id, a.created_by, a.reason, a.ng, a.review,
                        [c for c in a.critical.split(",") if c])
    elif argv and argv[0] == "register-saved":
        ap.add_argument("cmd"); ap.add_argument("--model-dir", required=True, type=Path)
        ap.add_argument("--manifest", required=True)
        ap.add_argument("--epochs", type=int, required=True); ap.add_argument("--best-epoch", type=int, required=True)
        a = ap.parse_args(argv)
        cfg = section("train")
        print(register_saved(a.model_dir, a.manifest, {
            "epochs": a.epochs, "batch": cfg["batch"], "grad_accum": cfg["grad_accum"], "lr": cfg["lr"],
            "optimizer": "AdamW", "grad_clip": GRAD_CLIP, "amp": False, "best_epoch": a.best_epoch,
            "base_model": BASE_MODEL_ID, "seed": load_manifest(a.manifest)[0]["seed"]}))
    else:
        ap.add_argument("--manifest", required=True)
        ap.add_argument("--epochs", type=int); ap.add_argument("--max-steps", type=int)
        a = ap.parse_args(argv)
        print(train(a.manifest, a.epochs, a.max_steps))


if __name__ == "__main__":
    main()
