"""PostgreSQL 접속. 프로세스마다 풀 상한을 둔다 (설계서 3장 DB 연결)."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from pilot.config import section

_pool: ConnectionPool | None = None


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        cfg = section("db")
        _pool = ConnectionPool(
            cfg["dsn"], min_size=1, max_size=cfg["pool_max"], open=True,
            check=ConnectionPool.check_connection,   # DB 재시작 뒤 끊긴 연결을 내주지 않는다
            kwargs={"row_factory": dict_row, "options": "-c search_path=pilot -c timezone=UTC"},
        )
    return _pool


@contextmanager
def tx() -> Iterator[psycopg.Connection]:
    """트랜잭션 하나. 블록이 정상 종료하면 커밋, 예외면 롤백."""
    with pool().connection() as conn:
        with conn.transaction():
            yield conn


def connect(**kw) -> psycopg.Connection:
    """풀 밖의 단독 연결 (COPY 일괄 적재, 스크립트용)."""
    cfg = section("db")
    return psycopg.connect(cfg["dsn"], row_factory=dict_row,
                           options="-c search_path=pilot -c timezone=UTC", **kw)


def close() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None
