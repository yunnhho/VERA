"""검수·장시간 운영 동안 시스템 유휴 절전을 막는다 (디스플레이는 꺼져도 된다).

usage: python -m tools.keepawake --hours 16      (var/locks/keepawake.stop 파일이 생기면 일찍 끝남)
덮개 닫기·전원 버튼·배터리 부족 절전은 막지 못한다.
"""
from __future__ import annotations

import argparse
import ctypes
import time

from pilot.config import ROOT

ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
STOP = ROOT / "var" / "locks" / "keepawake.stop"


def held() -> bool:
    st = ctypes.c_ulong()
    ctypes.windll.powrprof.CallNtPowerInformation(16, None, 0, ctypes.byref(st), ctypes.sizeof(st))
    return bool(st.value & ES_SYSTEM_REQUIRED)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, required=True)
    end = time.time() + ap.parse_args().hours * 3600
    STOP.unlink(missing_ok=True)
    k = ctypes.windll.kernel32
    k.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    print(f"keepawake on, system SYSTEM_REQUIRED={held()}", flush=True)
    try:
        while time.time() < end and not STOP.exists():
            time.sleep(30)
    finally:
        k.SetThreadExecutionState(ES_CONTINUOUS)
        print("keepawake off", flush=True)


if __name__ == "__main__":
    main()
