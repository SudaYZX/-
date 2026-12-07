"""配置映射。

密钥类字段一律不设默认值：缺失时 pydantic 会直接抛 ValidationError，
服务无法在"用弱默认密钥静默跑起来"的状态下启动。
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE_PATH = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    database_url: str = Field(
        default="postgresql+psycopg://customer_service:customer_service@localhost:5432/customer_service",
        description="PostgreSQL 连接串",
    )

    # ---- 令牌 ----
    jwt_secret: str = Field(description="门户令牌签名密钥（至少 32 字符）")
    edu_service_jwt_secret: str = Field(description="下游业务令牌签名密钥（至少 32 字符）")
    internal_service_token: str = Field(description="服务间调用令牌")
    jwt_algorithm: str = Field(default="HS256", description="JWT 签名算法")

    # ---- 服务 ----
    api_host: str = Field(default="127.0.0.1", description="监听地址")
    api_port: int = Field(default=8000, description="监听端口")
    cors_origins: list[str] = Field(
        default=[
            "http://localhost:5183",
            "http://127.0.0.1:5183",
            "http://localhost:5184",
            "http://127.0.0.1:5184",
        ],
        description="允许跨域的来源",
    )

    # ---- 会话行为 ----
    conversation_idle_timeout_minutes: int = Field(default=30, description="AI 模式下会话空闲多久后关闭")
    message_merge_delay_ms: int = Field(default=800, description="连发消息合并窗口（毫秒）")
    ai_worker_poll_interval_ms: int = Field(default=100, description="轮次轮询间隔（毫秒）")
    ai_worker_max_attempts: int = Field(default=3, description="单个轮次调用 AI 的最大尝试次数")
    ai_worker_retry_delay_seconds: int = Field(default=2, description="重试延迟（秒）")
    ai_timeout_seconds: int = Field(default=30, description="调用 AI 服务的 HTTP 超时")

    # ---- 下游地址 ----
    edu_service_url: str = Field(default="http://127.0.0.1:8001/api/v1", description="教育业务适配层地址")
    ai_service_url: str = Field(default="http://127.0.0.1:8002", description="AI 服务地址")

    # ---- Redis ----
    redis_host: str = Field(default="127.0.0.1", description="Redis 主机")
    redis_port: int = Field(default=6379, description="Redis 端口")
    redis_password: str = Field(default="", description="Redis 密码，空表示无密码")
    redis_channel_prefix: str = Field(default="", description="Redis 频道前缀")

    model_config = SettingsConfigDict(env_file=ENV_FILE_PATH, extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
