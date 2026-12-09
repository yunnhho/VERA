"""Roboflow Universe의 NEU-DET 사본(CC BY 4.0 표기)을 COCO 형식으로 받는다.

API 키는 환경 변수 ROBOFLOW_API_KEY로만 받는다. 결과: var/datasets/neu_det_rf/ (train/valid/test + _annotations.coco.json)
usage: python -m tools.fetch_roboflow [--version N]
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import zipfile

import requests

from pilot.config import ROOT

WORKSPACE = os.environ.get("RF_WORKSPACE", "class-f1lf9")
PROJECT = os.environ.get("RF_PROJECT", "neu-surface-defect-database")
OUT = ROOT / "var" / "datasets" / "neu_det_rf"
API = "https://api.roboflow.com"


def get_json(url: str, key: str, timeout: int = 60) -> dict:
    """키가 에러 메시지·로그에 남지 않도록 URL을 가린다."""
    r = requests.get(url, params={"api_key": key}, timeout=timeout)
    if not r.ok:
        raise SystemExit(f"Roboflow {r.status_code}: {url} :: {r.text[:200].replace(key, '***')}")
    return r.json()


def latest_version(key: str) -> int:
    versions = get_json(f"{API}/{WORKSPACE}/{PROJECT}", key)["project"]["versions"]
    return max(int(v["id"].rsplit("/", 1)[-1]) for v in versions)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", type=int)
    key = os.environ.get("ROBOFLOW_API_KEY")
    if not key:
        raise SystemExit("ROBOFLOW_API_KEY 환경 변수가 없습니다")
    ver = ap.parse_args().version or latest_version(key)
    link = get_json(f"{API}/{WORKSPACE}/{PROJECT}/{ver}/coco", key, 120)["export"]["link"]
    blob = requests.get(link, timeout=600).content
    OUT.mkdir(parents=True, exist_ok=True)
    zipfile.ZipFile(io.BytesIO(blob)).extractall(OUT)
    meta = {"source": f"https://universe.roboflow.com/{WORKSPACE}/{PROJECT}/dataset/{ver}",
            "license": "CC BY 4.0 (Roboflow 표기)", "version": ver,
            "zip_sha256": hashlib.sha256(blob).hexdigest(), "zip_bytes": len(blob)}
    (OUT / "SOURCE.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False))


if __name__ == "__main__":
    main()
