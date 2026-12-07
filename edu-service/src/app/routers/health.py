"""健康检查：区分存活探针与就绪探针。"""

from __future__ import annotations

import time

from fastapi import APIRouter, Response, status

from src.infrastructure.db import fetch_one

router = APIRouter(tags=["health"])

_STARTED_AT = time.time()


@router.get("/health", summary="存活探针")
def health() -> dict[str, object]:
    return {"code": 0, "message": "ok", "data": {"status": "ok", "uptimeSeconds": int(time.time() - _STARTED_AT)}}


@router.get("/health/ready", summary="就绪探针（会真实访问 MySQL）")
def ready(response: Response) -> dict[str, object]:
    started = time.perf_counter()
    try:
        fetch_one("SELECT 1 AS ok")
    except Exception as exc:  # noqa: BLE001 - 探针需要吞掉任何异常并如实上报
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "code": 1,
            "message": "database unavailable",
            "data": {"status": "degraded", "database": "down", "detail": str(exc)[:200]},
        }
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "status": "ready",
            "database": "up",
            "latencyMs": round((time.perf_counter() - started) * 1000, 2),
        },
    }
