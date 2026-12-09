"""설정 로더: config/pilot.toml + 환경 변수 덮어쓰기 (PILOT_DB_DSN, PILOT_CONFIG)."""
from __future__ import annotations

import os
import tomllib
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def settings() -> dict:
    path = Path(os.environ.get("PILOT_CONFIG", ROOT / "config" / "pilot.toml"))
    with path.open("rb") as f:
        cfg = tomllib.load(f)
    if dsn := os.environ.get("PILOT_DB_DSN"):
        cfg["db"]["dsn"] = dsn
    for key in cfg["paths"]:
        if key != "backup_target":
            Path(cfg["paths"][key]).mkdir(parents=True, exist_ok=True)
    return cfg


def section(name: str) -> dict:
    return settings()[name]
