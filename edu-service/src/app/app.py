"""教育业务服务入口。

对外只暴露一套接口：``/api/v1``（BFF 适配层，返回 success/code/message/data）。
内部业务 router 通过 ``education.py`` 直接调用，不再额外挂载第二个 FastAPI 应用，
避免同一批接口以两种响应结构暴露两次。

需要原始响应结构时（例如本地调试或测试），可以直接运行
``uvicorn src.app.data_api:app`` 启动独立的数据接口应用。
"""

import logging
import os
from contextlib import asynccontextmanager

import pymysql
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from .errors import AppError
from .routers import education
from .routers.health import router as health_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    from .dependencies import _secret  # 延迟导入，避免模块级读取环境变量

    _secret("JWT_SECRET")
    _secret("EDU_SERVICE_JWT_SECRET")
    if not os.environ.get("DB_HOST"):
        raise RuntimeError("缺少数据库配置 DB_HOST，请检查 .env")
    yield


app = FastAPI(
    title="教育业务服务",
    version="0.2.0",
    description="在线教育业务数据接口：课程、订单、支付退款、学习进度、工单与客服办理确认。",
    lifespan=lifespan,
)


@app.exception_handler(AppError)
async def business_error(request, exc):
    if request.method == "POST":
        return JSONResponse({"detail": exc.message}, status_code=exc.status_code)
    return JSONResponse({"success": False, "code": exc.code, "message": exc.message, "data": None})


@app.exception_handler(pymysql.MySQLError)
async def database_error(request, exc):
    logger.exception("教育业务数据库调用失败")
    return JSONResponse({"detail": "教育业务服务暂时不可用"}, status_code=502)


app.include_router(health_router)
app.include_router(education.router)
