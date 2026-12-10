# Linux(Ubuntu) 판: pilot/ops/backup.py 의 이식본. 배포 시 scripts/linux_apply.sh 가 원본 자리에 덮어쓴다.
"""백업 (설계서 3장 v1.4·v1.5): 임시 폴더 복사 -> manifest(sha256) -> COMPLETE -> rename. COMPLETE만 유효.

    python -m pilot.ops.backup run | verify <dir> | restore-test [dir]
대상 경로는 PILOT_BACKUP_TARGET (없으면 paths.backup_target). pg_dump는 pilot 스키마 전체(합성 이력 포함), dataset.params는 별도 JSON으로도 남긴다.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from pilot import db
from pilot.config import ROOT, section

log = logging.getLogger("backup")
PG_BIN = Path(os.environ.get("PILOT_PG_BIN", "/usr/lib/postgresql/16/bin"))
RESTORE_DB = "pilot_restore_test"
MAX_ATTEMPTS = 3
COMPLETE = "COMPLETE"
MANIFEST = "manifest.json"
MANIFEST_SHA = "manifest.sha256"
# 복구 시험에서 건수를 비교하는 append-only 테이블 (백업 중에도 늘어날 수 있어 [전, 후] 범위로 비교)
COUNT_TABLES = ("inspection", "defect", "report", "report_review", "model_registry", "threshold_set",
                "threshold_rule", "camera_config", "prediction", "vision_image", "message_review",
                "image_check", "annotation_version", "split_manifest")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def target_root() -> Path:
    return Path(os.environ.get("PILOT_BACKUP_TARGET") or section("paths")["backup_target"])


def default_sources() -> dict[str, Path]:
    p = section("paths")
    return {"images": Path(p["images"]), "labels": Path(p["data_root"]) / "labels",
            "models": Path(p["models"]), "config": ROOT / "config"}


def _copy_tree(src: Path, dst: Path) -> None:
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    elif src.is_file():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def _registry_artifacts() -> list[Path]:
    with db.tx() as conn:
        return [Path(r["artifact_path"]) for r in conn.execute("SELECT artifact_path FROM model_registry")]


def _count_tables() -> dict[str, int]:
    with db.tx() as conn:
        return {t: conn.execute(f"SELECT count(*) AS n FROM {t}").fetchone()["n"] for t in COUNT_TABLES}


def _pg_dump(out: Path) -> None:
    cfg = section("db")["dsn"]
    kv = dict(p.split("=", 1) for p in cfg.split())
    cmd = [str(PG_BIN / "pg_dump"), "-Fc", "-w", "-U", "postgres", "-h", kv.get("host", "localhost"),
           "-p", kv.get("port", "5432"), "-d", kv.get("dbname", "pilot"), "-n", "pilot", "-f", str(out)]
    subprocess.run(cmd, check=True, capture_output=True, text=True, errors="replace", timeout=1800)


def _dataset_params(out: Path) -> None:
    with db.tx() as conn:
        rows = conn.execute("SELECT dataset_id, kind, seed, generator_version, params FROM dataset "
                            "WHERE kind <> 'LIVE'").fetchall()
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def build_manifest(root: Path, extra: dict) -> str:
    files = [{"path": p.relative_to(root).as_posix(), "size": p.stat().st_size, "sha256": sha256_file(p)}
             for p in sorted(root.rglob("*")) if p.is_file() and p.name not in (MANIFEST, MANIFEST_SHA, COMPLETE)]
    (root / MANIFEST).write_text(json.dumps({**extra, "files": files}, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
    digest = sha256_file(root / MANIFEST)
    (root / MANIFEST_SHA).write_text(digest, encoding="ascii")
    return digest


def _write_complete(root: Path, digest: str) -> None:
    (root / COMPLETE).write_text(digest, encoding="ascii")


def copy_assets(work: Path, sources: dict[str, Path], dump: bool) -> dict:
    """work/files 아래에 복사하고 manifest에 넣을 부가 정보(db_counts 등)를 돌려준다."""
    files = work / "files"
    files.mkdir(parents=True, exist_ok=True)
    extra: dict = {"sources": {k: str(v) for k, v in sources.items()}}
    if dump:
        # DB를 먼저 덤프하고 파일을 나중에 복사한다. P2는 파일 저장 후 커밋하므로, 덤프가 참조하는 이미지는
        # 덤프 시점에 이미 디스크에 있다 -> 운영 중 백업이어도 덤프의 모든 이미지가 백업에 들어간다.
        _dataset_params(files / "dataset_params.json")
        before = _count_tables()
        _pg_dump(files / "pilot.dump")
        extra["db_counts_before"], extra["db_counts_after"] = before, _count_tables()
        for art in _registry_artifacts():
            if art.exists():
                _copy_tree(art, files / "registry" / art.name)
    for group, src in sources.items():
        _copy_tree(src, files / group)
    return extra


def _log_attempt(started: datetime, attempt: int, status: str, targets: dict, **kw) -> None:
    try:
        with db.tx() as conn:
            conn.execute(
                "INSERT INTO backup_log (started_at, finished_at, status, attempt, targets, manifest_path,"
                " manifest_sha256, total_bytes, error) VALUES (%s, now(), %s, %s, %s, %s, %s, %s, %s)",
                (started, status, attempt, Jsonb(targets), kw.get("manifest_path"), kw.get("sha"),
                 kw.get("total_bytes"), kw.get("error")))
    except Exception:
        log.exception("backup_log 기록 실패")


def backup_once(target: Path, sources: dict[str, Path], dump: bool = True) -> tuple[Path, str, int]:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    work = target / f"{stamp}.partial"
    work.mkdir(parents=True)
    try:
        extra = copy_assets(work, sources, dump)
        digest = build_manifest(work, {"created_at": stamp, **extra})
        _write_complete(work, digest)
        final = target / stamp
        work.rename(final)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)  # 강제 종료로 남은 .partial은 COMPLETE가 없어 무효
        raise
    total = sum(p.stat().st_size for p in final.rglob("*") if p.is_file())
    return final, digest, total


def run(target: Path | None = None, sources: dict[str, Path] | None = None, dump: bool = True,
        record: bool = True) -> Path | None:
    target = target or target_root()
    sources = sources if sources is not None else default_sources()
    started = datetime.now(timezone.utc)
    targets = {k: str(v) for k, v in sources.items()} | {"target": str(target)}
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        log.error("백업 대상 사용 불가: %s (%s)", target, e)
        if record:
            _log_attempt(started, 1, "FAILED", targets, error=f"target unavailable: {e}")
        return None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        started = datetime.now(timezone.utc)
        try:
            final, digest, total = backup_once(target, sources, dump)
        except Exception as e:  # 임시 폴더(.partial)는 COMPLETE가 없어 무효로 남는다
            log.exception("백업 시도 %d 실패", attempt)
            if record:
                _log_attempt(started, attempt, "FAILED", targets, error=repr(e)[:500])
            continue
        if record:
            _log_attempt(started, attempt, "COMPLETE", targets, manifest_path=str(final / MANIFEST),
                         sha=digest, total_bytes=total)
        log.info("백업 완료 %s (%d bytes)", final, total)
        return final
    return None


def verify(backup_dir: Path) -> list[str]:
    """문제 목록을 돌려준다. 비어 있으면 유효한 백업이다."""
    d = Path(backup_dir)
    if not (d / COMPLETE).is_file():
        return ["COMPLETE marker missing (incomplete backup)"]
    if not (d / MANIFEST).is_file() or not (d / MANIFEST_SHA).is_file():
        return ["manifest missing"]
    digest = sha256_file(d / MANIFEST)
    if digest != (d / MANIFEST_SHA).read_text(encoding="ascii").strip() or \
            digest != (d / COMPLETE).read_text(encoding="ascii").strip():
        return ["manifest hash mismatch"]
    manifest = json.loads((d / MANIFEST).read_text(encoding="utf-8"))
    problems, listed = [], set()
    for f in manifest["files"]:
        listed.add(f["path"])
        p = d / f["path"]
        if not p.is_file():
            problems.append(f"missing: {f['path']}")
        elif p.stat().st_size != f["size"] or sha256_file(p) != f["sha256"]:
            problems.append(f"mismatch: {f['path']}")
    skip = {MANIFEST, MANIFEST_SHA, COMPLETE}
    problems += [f"unlisted: {p.relative_to(d).as_posix()}" for p in d.rglob("*")
                 if p.is_file() and p.name not in skip and p.relative_to(d).as_posix() not in listed]
    return problems


def latest_complete(target: Path) -> Path | None:
    for d in sorted((p for p in target.iterdir() if p.is_dir() and not p.name.endswith(".partial")), reverse=True):
        if (d / COMPLETE).is_file():
            return d
    return None


def _admin_conn() -> psycopg.Connection:
    return psycopg.connect("host=localhost port=5432 dbname=postgres user=postgres", autocommit=True)


def restore_test(backup_dir: Path) -> dict:
    """덤프를 scratch DB에 복원해 건수와 이미지 hash를 원본 기록과 비교한다."""
    problems = verify(backup_dir)
    if problems:
        return {"ok": False, "problems": problems}
    manifest = json.loads((backup_dir / MANIFEST).read_text(encoding="utf-8"))
    lo, hi = manifest["db_counts_before"], manifest["db_counts_after"]
    with _admin_conn() as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {RESTORE_DB} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {RESTORE_DB}")
    try:
        subprocess.run([str(PG_BIN / "pg_restore"), "-w", "-U", "postgres", "-h", "localhost",
                        "-d", RESTORE_DB, "--no-owner", str(backup_dir / "files" / "pilot.dump")],
                       check=True, capture_output=True, text=True, errors="replace", timeout=1800)
        result = _compare(backup_dir, manifest, lo, hi)
    finally:
        with _admin_conn() as admin:
            admin.execute(f"DROP DATABASE IF EXISTS {RESTORE_DB} WITH (FORCE)")
    return result


def _compare(backup_dir: Path, manifest: dict, lo: dict, hi: dict) -> dict:
    img_root = Path(manifest["sources"]["images"])
    problems: list[str] = []
    with psycopg.connect(f"host=localhost port=5432 dbname={RESTORE_DB} user=postgres",
                         options="-c search_path=pilot") as conn:
        counts = {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in COUNT_TABLES}
        for t, n in counts.items():
            if not lo[t] <= n <= hi[t]:
                problems.append(f"count {t}: restored={n} expected {lo[t]}..{hi[t]}")
        # 합성 이력(synthetic://)은 파일이 없고, 백업 전에 이미 MISSING/CORRUPT로 판정된 이미지는 비교에서 뺀다
        refs = conn.execute("""SELECT DISTINCT i.image_path, i.image_sha256 FROM inspection i
                               LEFT JOIN v_image_status s ON s.inspection_id = i.inspection_id
                               WHERE i.method = 'AI' AND i.image_path IS NOT NULL
                                 AND i.image_path NOT LIKE 'synthetic://%%'
                                 AND COALESCE(s.status, 'OK') = 'OK'""").fetchall()
        known_bad = conn.execute("""SELECT count(*) FROM inspection i JOIN v_image_status s USING (inspection_id)
                                    WHERE i.image_path NOT LIKE 'synthetic://%%' AND s.status <> 'OK'""").fetchone()[0]
    n_ok = 0
    for path, sha in refs:
        p = Path(path)
        rel = p.relative_to(img_root) if p.is_absolute() and p.is_relative_to(img_root) else p
        f = backup_dir / "files" / "images" / rel
        if not f.is_file():
            problems.append(f"image missing in backup: {path}")
        elif sha256_file(f) != sha:
            problems.append(f"image hash differs from DB: {path}")
        else:
            n_ok += 1
    return {"ok": not problems, "problems": problems[:50], "n_problems": len(problems), "counts": counts,
            "images_checked": len(refs), "images_ok": n_ok, "excluded_known_missing_or_corrupt": known_bad}


def main(argv: list[str]) -> int:
    from pilot.proc import setup_logging
    setup_logging("backup")
    cmd = argv[0] if argv else ""
    if cmd == "run":
        return 0 if run() else 1
    if cmd == "verify" and len(argv) == 2:
        problems = verify(Path(argv[1]))
        sys.stdout.write("OK\n" if not problems else "\n".join(problems) + "\n")
        return 1 if problems else 0
    if cmd == "restore-test":
        d = Path(argv[1]) if len(argv) > 1 else latest_complete(target_root())
        if d is None:
            log.error("복구 시험할 COMPLETE 백업이 없다")
            return 1
        res = restore_test(d)
        sys.stdout.write(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
        return 0 if res["ok"] else 1
    sys.stderr.write("usage: python -m pilot.ops.backup run | verify <dir> | restore-test [dir]\n")
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
