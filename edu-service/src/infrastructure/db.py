"""同步 MySQL 访问层。

连接由 SQLAlchemy 的 ``QueuePool`` 统一管理，避免每次查询都重新握手：

- 池大小默认 10，溢出上限 20，``pool_pre_ping`` 在取连接时探活；
- ``pool_recycle=1800`` 规避 MySQL 默认 8 小时 ``wait_timeout`` 断连；
- ``transaction()`` 通过 ``ContextVar`` 让同一请求内的多次查询共享一个事务，
  嵌套调用不会重复开事务。

之所以保留同步实现：业务代码全部是同步函数，FastAPI 会放到线程池执行，
配合连接池后阻塞成本可以接受；改成 async 需要重写全部 router，收益不足以覆盖风险。
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, cast

from pymysql.cursors import DictCursor
from sqlalchemy import create_engine
from sqlalchemy.pool import QueuePool

from src.common.settings import DB_CONFIG


def _dsn() -> str:
    return (
        f"mysql+pymysql://{DB_CONFIG['user']}:{DB_CONFIG['password']}"
        f"@{DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['database']}"
        f"?charset=utf8mb4"
    )


engine = create_engine(
    _dsn(),
    poolclass=QueuePool,
    pool_size=int(os.getenv("DB_POOL_SIZE", "10")),
    max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "20")),
    pool_pre_ping=True,
    pool_recycle=1800,
    future=True,
)

_transaction: ContextVar[Any] = ContextVar("edu_transaction", default=None)


@contextmanager
def transaction():
    """在已有事务中复用连接，没有则开一个新事务。"""
    with db_cursor() as (conn, cursor):
        token = _transaction.set(conn)
        try:
            yield cursor
        finally:
            _transaction.reset(token)


@contextmanager
def db_cursor(dict_cursor: bool = True) -> Iterator[tuple[Any, Any]]:
    active = _transaction.get()
    if active is not None:
        with active.cursor(DictCursor if dict_cursor else None) as cursor:
            yield active, cursor
        return

    conn = engine.raw_connection()
    cursor = conn.cursor(DictCursor if dict_cursor else None)
    try:
        yield conn, cursor
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()  # 归还到连接池，而不是真正断开


def fetch_one(sql: str, params: Any | None = None) -> dict[str, Any] | None:
    with db_cursor() as (_, cursor):
        cursor.execute(sql, params)
        return cast(dict[str, Any] | None, cursor.fetchone())


def fetch_all(sql: str, params: Any | None = None) -> list[dict[str, Any]]:
    with db_cursor() as (_, cursor):
        cursor.execute(sql, params)
        return cast(list[dict[str, Any]], list(cursor.fetchall()))


def execute(sql: str, params: Any | None = None) -> int:
    with db_cursor() as (_, cursor):
        affected = cursor.execute(sql, params)
        return 0 if affected is None else int(affected)


def executemany(sql: str, params: Iterable[tuple[Any, ...]]) -> int:
    with db_cursor() as (_, cursor):
        affected = cursor.executemany(sql, params)
        return 0 if affected is None else int(affected)
