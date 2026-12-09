"""비전 데이터셋: COCO(Roboflow) import, 샘플 단위 split manifest, manifest-only 로더, 합성 데이터 생성.

CLI:
  python -m pilot.vision.dataset import <coco_root> --approved-by NAME
  python -m pilot.vision.dataset synth --out <dir> --n 1200
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import random
import shutil
from pathlib import Path

import cv2
import numpy as np
import torch
from torch.utils.data import Dataset

from pilot.config import section

log = logging.getLogger("vision.dataset")
SPLITS = ("train", "val", "test")
ROBOFLOW_DIRS = {"train": "train", "valid": "valid", "val": "valid", "test": "test"}
RATIOS = (0.70, 0.15, 0.15)
SEED = 42
ANN_FILE = "annotations.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_sha256(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False).encode()).hexdigest()


def sample_stem(file_name: str) -> str:
    """Roboflow 증강본은 `<원본>.rf.<hash>.jpg`. `.rf.` 앞이 같은 원본 샘플."""
    name = Path(file_name).name
    return name.split(".rf.")[0] if ".rf." in name else Path(name).stem


def split_samples(sample_ids: list[str], seed: int = SEED, ratios=RATIOS) -> dict[str, list[str]]:
    ids = sorted(set(sample_ids))
    random.Random(seed).shuffle(ids)
    n = len(ids)
    n_train, n_val = round(n * ratios[0]), round(n * ratios[1])
    return {"train": sorted(ids[:n_train]), "val": sorted(ids[n_train:n_train + n_val]),
            "test": sorted(ids[n_train + n_val:])}


# ---------------------------------------------------------------- import
def _read_coco(coco_root: Path) -> list[tuple[Path, dict]]:
    found = []
    for d in sorted(p for p in coco_root.iterdir() if p.is_dir()):
        ann = d / "_annotations.coco.json"
        if ann.exists():
            found.append((d, json.loads(ann.read_text(encoding="utf-8"))))
    if not found:
        raise SystemExit(f"{coco_root}: _annotations.coco.json 이 있는 하위 폴더가 없다")
    return found


def build_workspace(coco_root: Path, ws_dir: Path, ws: str) -> dict:
    """이미지를 ws_dir/images 로 복사하고 정규화한 annotations 를 만든다 (Roboflow 자체 split 은 무시)."""
    parts = _read_coco(coco_root)
    used = {a["category_id"] for _, c in parts for a in c["annotations"]}
    cats = {}
    for _, c in parts:                                  # 주석이 없는 placeholder category 는 버린다
        for cat in c["categories"]:
            if cat["id"] in used:
                cats[cat["id"]] = cat["name"]
    cat_ids = sorted(cats)
    classes = [cats[i] for i in cat_ids]
    cid_map = {cid: i for i, cid in enumerate(cat_ids)}
    (ws_dir / "images").mkdir(parents=True, exist_ok=True)
    images, annotations, seen = [], [], {}
    for sub, coco in parts:
        by_img: dict[int, list] = {}
        for a in coco["annotations"]:
            by_img.setdefault(a["image_id"], []).append(a)
        for im in sorted(coco["images"], key=lambda x: x["file_name"]):
            fn = im["file_name"]
            if fn in seen:
                fn = f"{sub.name}_{fn}"
            dst = ws_dir / "images" / fn
            shutil.copyfile(sub / im["file_name"], dst)
            iid = f"{ws}:{fn}"
            seen[fn] = iid
            images.append({"image_id": iid, "sample_id": f"{ws}:{sample_stem(im['file_name'])}",
                           "file_name": f"images/{fn}", "width": im["width"], "height": im["height"],
                           "sha256": sha256_file(dst)})
            for a in by_img.get(im["id"], []):
                annotations.append({"image_id": iid, "category_id": cid_map[a["category_id"]],
                                    "bbox": [float(v) for v in a["bbox"]]})
    return {"classes": classes, "images": images, "annotations": annotations}


def import_coco(coco_root: Path, approved_by: str, workspace_name: str | None = None) -> str:
    from pilot import db
    root = Path(section("paths")["data_root"]) / "vision"
    sha8 = canonical_sha256([c for _, c in _read_coco(coco_root)])[:8]
    ws = workspace_name or f"ws-{coco_root.resolve().name}-{sha8}"
    ws_dir = root / ws
    ann = build_workspace(coco_root, ws_dir, ws)
    (ws_dir / ANN_FILE).write_text(json.dumps(ann, ensure_ascii=False, indent=1), encoding="utf-8")
    export_sha = sha256_file(ws_dir / ANN_FILE)
    samples = sorted({i["sample_id"] for i in ann["images"]})
    manifest = {"workspace": ws, "seed": SEED, "ratios": list(RATIOS), "classes": ann["classes"],
                "splits": split_samples(samples)}
    msha = canonical_sha256(manifest)
    sm_id = f"sm-{msha[:12]}"
    # 샘플의 첫 이미지를 원본, 나머지를 증강본(source_image_id)으로 기록
    first: dict[str, str] = {}
    rows = []
    for im in ann["images"]:
        src = first.setdefault(im["sample_id"], im["image_id"])
        rows.append((im["image_id"], im["sample_id"], f"import-{ws}", str(ws_dir / im["file_name"]),
                     im["sha256"], None if src == im["image_id"] else src))
    with db.tx() as conn:
        conn.execute("""INSERT INTO annotation_version (annotation_version_id, tool, export_path, export_sha256,
                        approved, approved_by) VALUES (%s,'LABEL_STUDIO',%s,%s,true,%s)
                        ON CONFLICT DO NOTHING""", (ws, str(ws_dir / ANN_FILE), export_sha, approved_by))
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO vision_sample (sample_id, description) VALUES (%s,%s) "
                            "ON CONFLICT DO NOTHING", [(s, f"import {ws}") for s in samples])
            ordered = sorted(rows, key=lambda r: r[5] is not None)   # 원본 먼저 (self FK)
            cur.executemany("""INSERT INTO vision_image (image_id, sample_id, session_id, file_path, sha256,
                               source_image_id) VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""", ordered)
        conn.execute("""INSERT INTO split_manifest (split_manifest_id, kind, annotation_version_id, manifest,
                        manifest_sha256) VALUES (%s,'VISION',%s,%s::jsonb,%s) ON CONFLICT DO NOTHING""",
                     (sm_id, ws, json.dumps(manifest), msha))
    log.info("import 완료: annotation_version=%s split_manifest=%s samples=%d images=%d classes=%s sha256=%s",
             ws, sm_id, len(samples), len(ann["images"]), ann["classes"], msha)
    return sm_id


def load_manifest(split_manifest_id: str) -> tuple[dict, Path]:
    from pilot import db
    with db.tx() as conn:
        row = conn.execute("""SELECT m.manifest, a.export_path FROM split_manifest m
                              JOIN annotation_version a USING (annotation_version_id)
                              WHERE m.split_manifest_id = %s""", (split_manifest_id,)).fetchone()
    if row is None:
        raise SystemExit(f"split_manifest 없음: {split_manifest_id}")
    return row["manifest"], Path(row["export_path"]).parent


# ---------------------------------------------------------------- loader
class VisionDataset(Dataset):
    """manifest 의 해당 split 에 든 sample 의 이미지만 읽는다. augment 는 train 에서만 의미가 있다."""

    def __init__(self, workspace: Path, manifest: dict, split: str, augment: bool = False, size: int = 640):
        if split not in SPLITS:
            raise ValueError(split)
        self.workspace, self.size, self.augment = Path(workspace), size, augment
        ann = json.loads((self.workspace / ANN_FILE).read_text(encoding="utf-8"))
        allowed = set(manifest["splits"][split])
        self.classes: list[str] = ann["classes"]
        self.images = [i for i in ann["images"] if i["sample_id"] in allowed]
        by_img: dict[str, list] = {}
        for a in ann["annotations"]:
            by_img.setdefault(a["image_id"], []).append(a)
        self.anns = {i["image_id"]: by_img.get(i["image_id"], []) for i in self.images}
        self._rng = random.Random(0)

    def __len__(self) -> int:
        return len(self.images)

    def _read(self, path: Path) -> np.ndarray:
        img = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise IOError(f"이미지 디코딩 실패: {path}")
        return img

    def __getitem__(self, idx: int) -> dict:
        im = self.images[idx]
        bgr = self._read(self.workspace / im["file_name"])
        h, w = bgr.shape[:2]
        boxes = np.array([[a["bbox"][0] / w, a["bbox"][1] / h, (a["bbox"][0] + a["bbox"][2]) / w,
                           (a["bbox"][1] + a["bbox"][3]) / h] for a in self.anns[im["image_id"]]],
                         dtype=np.float32).reshape(-1, 4)            # x1y1x2y2 정규화
        labels = np.array([a["category_id"] for a in self.anns[im["image_id"]]], dtype=np.int64)
        if self.augment:
            bgr, boxes = self._augment(bgr, boxes)
        rgb = cv2.cvtColor(cv2.resize(bgr, (self.size, self.size)), cv2.COLOR_BGR2RGB)
        pix = torch.from_numpy(rgb).permute(2, 0, 1).float().div_(255.0)
        b = torch.from_numpy(boxes).clamp(0, 1)
        cxcywh = torch.stack([(b[:, 0] + b[:, 2]) / 2, (b[:, 1] + b[:, 3]) / 2,
                              b[:, 2] - b[:, 0], b[:, 3] - b[:, 1]], -1)
        return {"pixel_values": pix, "class_labels": torch.from_numpy(labels), "boxes": cxcywh,
                "image_id": im["image_id"], "orig_size": (h, w)}

    def _augment(self, bgr: np.ndarray, boxes: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        r = self._rng
        if r.random() < 0.5:
            bgr = bgr[:, ::-1]
            boxes = boxes.copy()
            boxes[:, [0, 2]] = 1.0 - boxes[:, [2, 0]]
        if r.random() < 0.5:
            bgr = bgr[::-1]
            boxes = boxes.copy()
            boxes[:, [1, 3]] = 1.0 - boxes[:, [3, 1]]
        alpha, beta = r.uniform(0.8, 1.2), r.uniform(-20, 20)
        return np.ascontiguousarray(cv2.convertScaleAbs(bgr, alpha=alpha, beta=beta)), boxes


def collate(batch: list[dict]) -> dict:
    return {"pixel_values": torch.stack([b["pixel_values"] for b in batch]),
            "labels": [{"class_labels": b["class_labels"], "boxes": b["boxes"]} for b in batch],
            "image_ids": [b["image_id"] for b in batch], "orig_sizes": [b["orig_size"] for b in batch]}


# ---------------------------------------------------------------- synth
SYNTH_CLASSES = ["scratch", "spot", "patch", "crack", "dent", "stain"]


def _background(rng: np.random.Generator, w: int, h: int) -> np.ndarray:
    base = rng.uniform(110, 150)
    noise = cv2.GaussianBlur(rng.normal(0, 18, (h, w)).astype(np.float32), (0, 0), 0.8)
    grad = np.linspace(-10, 10, w, dtype=np.float32)[None, :] * rng.uniform(-1, 1)
    gray = np.clip(base + noise + grad, 0, 255).astype(np.uint8)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)


def _draw_defect(img: np.ndarray, cls: str, rng: np.random.Generator) -> tuple[int, int, int, int]:
    h, w = img.shape[:2]
    if cls == "scratch":
        x, y, L = int(rng.integers(40, w - 160)), int(rng.integers(40, h - 80)), int(rng.integers(60, 140))
        dy = int(rng.integers(-25, 25))
        cv2.line(img, (x, y), (x + L, y + dy), (225, 225, 225), 2)
        pts = [(x, y), (x + L, y + dy)]
    elif cls == "spot":
        r = int(rng.integers(6, 14))
        cx, cy = int(rng.integers(40, w - 40)), int(rng.integers(40, h - 40))
        cv2.circle(img, (cx, cy), r, (30, 30, 30), -1)
        pts = [(cx - r, cy - r), (cx + r, cy + r)]
    elif cls == "patch":
        x, y = int(rng.integers(30, w - 130)), int(rng.integers(30, h - 110))
        pw, ph = int(rng.integers(40, 90)), int(rng.integers(30, 70))
        ov = img.copy()
        cv2.rectangle(ov, (x, y), (x + pw, y + ph), (60, 90, 170), -1)
        img[:] = cv2.addWeighted(ov, 0.6, img, 0.4, 0)
        pts = [(x, y), (x + pw, y + ph)]
    elif cls == "crack":
        x, y = int(rng.integers(40, w - 140)), int(rng.integers(40, h - 140))
        pts = [(x, y)]
        for _ in range(4):
            x, y = x + int(rng.integers(8, 30)), y + int(rng.integers(-5, 35))
            pts.append((x, y))
        cv2.polylines(img, [np.array(pts)], False, (15, 15, 15), 2)
    elif cls == "dent":
        cx, cy = int(rng.integers(60, w - 60)), int(rng.integers(60, h - 60))
        ax, ay = int(rng.integers(18, 40)), int(rng.integers(12, 28))
        cv2.ellipse(img, (cx, cy), (ax, ay), 0, 0, 360, (90, 90, 90), -1)
        cv2.ellipse(img, (cx, cy), (ax, ay), 0, 0, 360, (200, 200, 200), 2)
        pts = [(cx - ax, cy - ay), (cx + ax, cy + ay)]
    else:  # stain
        cx, cy = int(rng.integers(60, w - 60)), int(rng.integers(60, h - 60))
        r = int(rng.integers(20, 40))
        ov = img.copy()
        cv2.circle(ov, (cx, cy), r, (40, 110, 150), -1)
        img[:] = cv2.addWeighted(cv2.GaussianBlur(ov, (0, 0), 4), 0.5, img, 0.5, 0)
        pts = [(cx - r, cy - r), (cx + r, cy + r)]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    pad = 3
    return (max(min(xs) - pad, 0), max(min(ys) - pad, 0), min(max(xs) + pad, w), min(max(ys) + pad, h))


def synth(out: Path, n: int, n_classes: int = 5, seed: int = 7, w: int = 640, h: int = 480) -> None:
    """Roboflow 형식 합성 COCO. 일부 이미지는 좌우 반전 증강본(`.rf.` 이름)을 같은 폴더에 둔다."""
    classes = SYNTH_CLASSES[:max(3, min(6, n_classes))]
    rng = np.random.default_rng(seed)
    split_of = {i: s for i, s in enumerate(rng.choice(["train", "valid", "test"], n, p=[.8, .1, .1]))}
    coco = {s: {"images": [], "annotations": [], "categories":
                [{"id": 0, "name": "synthetic", "supercategory": "none"}] +
                [{"id": i + 1, "name": c, "supercategory": "synthetic"} for i, c in enumerate(classes)]}
            for s in ("train", "valid", "test")}
    for s in coco:
        (out / s).mkdir(parents=True, exist_ok=True)
    for i in range(n):
        s = split_of[i]
        img = _background(rng, w, h)
        boxes = []
        for _ in range(int(rng.choice([0, 1, 1, 2, 3]))):
            ci = int(rng.integers(0, len(classes)))
            boxes.append((ci + 1, _draw_defect(img, classes[ci], rng)))
        variants = [(img, boxes)]
        if s == "train" and rng.random() < 0.2:
            fl = [(c, (w - x2, y1, w - x1, y2)) for c, (x1, y1, x2, y2) in boxes]
            variants.append((np.ascontiguousarray(img[:, ::-1]), fl))
        for v_img, v_boxes in variants:
            fn = f"img{i:05d}_jpg.rf.{rng.integers(0, 2**32):08x}.jpg"
            cv2.imencode(".jpg", v_img, [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tofile(str(out / s / fn))
            c = coco[s]
            iid = len(c["images"])
            c["images"].append({"id": iid, "file_name": fn, "width": w, "height": h})
            for cat, (x1, y1, x2, y2) in v_boxes:
                c["annotations"].append({"id": len(c["annotations"]), "image_id": iid, "category_id": cat,
                                         "bbox": [x1, y1, x2 - x1, y2 - y1], "area": (x2 - x1) * (y2 - y1),
                                         "iscrowd": 0})
    for s, c in coco.items():
        (out / s / "_annotations.coco.json").write_text(json.dumps(c), encoding="utf-8")
    log.info("합성 데이터셋 생성: %s (%d 원본, classes=%s)", out, n, classes)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    ap = argparse.ArgumentParser(prog="pilot.vision.dataset")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("import")
    p.add_argument("coco_root", type=Path)
    p.add_argument("--approved-by", required=True)
    p.add_argument("--name")
    p = sub.add_parser("synth")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--n", type=int, default=1200)
    p.add_argument("--classes", type=int, default=5)
    p.add_argument("--seed", type=int, default=7)
    a = ap.parse_args(argv)
    if a.cmd == "import":
        print(import_coco(a.coco_root, a.approved_by, a.name))
    else:
        synth(a.out, a.n, a.classes, a.seed)


if __name__ == "__main__":
    main()
