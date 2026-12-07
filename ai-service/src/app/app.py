import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.agent.agent import create_ai_agent
from src.app.routers import run, admin
from src.common.settings import get_settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def lifespan(app: FastAPI):
    # 基于应用级别初始化了一个Agent对象，各个路由请求都能够使用到。
    settings = get_settings()
    for name, value in (
        ("JWT_SECRET", settings.jwt_secret),
        ("EDU_SERVICE_JWT_SECRET", settings.edu_service_jwt_secret),
        ("INTERNAL_SERVICE_TOKEN", settings.internal_service_token),
    ):
        if len(value) < 32 or value.startswith("please-"):
            raise RuntimeError(f"{name} 未配置或强度不足（至少 32 字符），请检查 .env")
    app.state.agent = create_ai_agent()  # type:ignore
    yield  # 处理路由请求


app = FastAPI(title="教育智能客服 AI 服务", version="0.2.0", lifespan=lifespan)
app.include_router(run.router)
app.include_router(admin.router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5183",
        "http://127.0.0.1:5183",
        "http://localhost:5184",
        "http://127.0.0.1:5184",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
