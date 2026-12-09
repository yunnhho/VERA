import json

import cv2
import numpy as np

from pilot.vision.dataset import (ANN_FILE, VisionDataset, build_workspace, sample_stem, split_samples,
                                  synth)


def test_sample_stem_groups_roboflow_augmented_copies():
    assert sample_stem("a_jpg.rf.123abc.jpg") == sample_stem("a_jpg.rf.999fff.jpg") == "a_jpg"
    assert sample_stem("plain.png") == "plain"


def test_split_is_deterministic_and_disjoint():
    ids = [f"s{i}" for i in range(100)]
    a, b = split_samples(ids), split_samples(list(reversed(ids)))
    assert a == b
    assert (len(a["train"]), len(a["val"]), len(a["test"])) == (70, 15, 15)
    assert not set(a["train"]) & set(a["val"]) and not set(a["train"]) & set(a["test"]) \
        and not set(a["val"]) & set(a["test"])


def _workspace(tmp_path):
    root = tmp_path / "coco"
    synth(root, 40)
    ws = tmp_path / "ws"
    ann = build_workspace(root, ws, "ws")
    (ws / ANN_FILE).write_text(json.dumps(ann), encoding="utf-8")
    return ws, ann


def test_synth_import_groups_samples_and_drops_placeholder_class(tmp_path):
    ws, ann = _workspace(tmp_path)
    assert "synthetic" not in ann["classes"] and len(ann["classes"]) == 5
    samples = {i["sample_id"] for i in ann["images"]}
    assert len(samples) <= len(ann["images"])
    assert len(samples) == 40                 # 증강본은 원본과 같은 sample
    assert len(ann["images"]) > 40


def test_loader_reads_only_manifest_images(tmp_path):
    ws, ann = _workspace(tmp_path)
    samples = sorted({i["sample_id"] for i in ann["images"]})
    manifest = {"splits": {"train": samples[:5], "val": samples[5:8], "test": samples[8:10]}}
    read = []

    class Spy(VisionDataset):
        def _read(self, path):
            read.append(path.name)
            return super()._read(path)

    for split in ("train", "val", "test"):
        ds = Spy(ws, manifest, split)
        for i in range(len(ds)):
            item = ds[i]
            assert item["pixel_values"].shape == (3, 640, 640)
    allowed = {i["file_name"].split("/")[-1] for i in ann["images"] if i["sample_id"] in set(samples[:10])}
    assert read and set(read) <= allowed
    others = {i["file_name"].split("/")[-1] for i in ann["images"]} - allowed
    assert not set(read) & others


def test_augment_flip_keeps_boxes_valid(tmp_path):
    ws, ann = _workspace(tmp_path)
    samples = sorted({i["sample_id"] for i in ann["images"]})
    ds = VisionDataset(ws, {"splits": {"train": samples, "val": [], "test": []}}, "train", augment=True)
    for i in range(len(ds)):
        b = ds[i]["boxes"]
        assert ((b >= 0) & (b <= 1)).all()
