"""令牌签发与校验。

两类令牌、两套密钥：

- **门户令牌**：浏览器持有，``aud=user-portal``，用 ``JWT_SECRET`` 签发与校验。
- **下游业务令牌**：customer-service 代表学员调用 ai-service / edu-service 时使用，
  ``aud=[ai-service, edu-service]``，用 ``EDU_SERVICE_JWT_SECRET`` 签发，默认 120 秒过期，
  并携带 ``scope``（read / write）。

下游令牌的短有效期是这里的关键防线：即使被截获，攻击窗口也只有两分钟；而写操作
还额外要求 ``scope=write``，该 scope 只在学员于页面完成确认后才签发。
"""

import time

import jwt
from fastapi import HTTPException, status

from src.app.schemas import CurrentUser
from src.common.settings.settings import get_settings

PORTAL_AUDIENCE = "user-portal"
DOWNSTREAM_AUDIENCES = ["ai-service", "edu-service"]
DOWNSTREAM_TTL_SECONDS = 120
MIN_SECRET_LENGTH = 32
_PLACEHOLDER_PREFIX = "please-"


def _secret(name: str, value: str) -> str:
    if len(value) < MIN_SECRET_LENGTH or value.startswith(_PLACEHOLDER_PREFIX):
        raise RuntimeError(
            f"{name} 未配置或强度不足（至少 {MIN_SECRET_LENGTH} 字符）。"
            '请执行 python -c "import secrets;print(secrets.token_urlsafe(48))" 生成后写入 .env'
        )
    return value


def _portal_secret() -> str:
    settings = get_settings()
    return _secret("JWT_SECRET", settings.jwt_secret)


def _service_secret() -> str:
    settings = get_settings()
    return _secret("EDU_SERVICE_JWT_SECRET", settings.edu_service_jwt_secret)


def authorized_user(authorization: str | None, *require_role: str) -> CurrentUser:
    """校验门户令牌并检查角色。"""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户身份认证失败")

    access_token = authorization.split(" ", 1)[1]
    current_user = decode_access_token(access_token)

    if current_user.role not in require_role:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="暂无访问接口资源的权限")
    return current_user


def decode_access_token(access_token: str) -> CurrentUser:
    """解析门户令牌（浏览器 / WebSocket 首帧）。"""
    settings = get_settings()
    try:
        claims = jwt.decode(
            access_token,
            key=_portal_secret(),
            algorithms=[settings.jwt_algorithm],
            audience=PORTAL_AUDIENCE,
            options={"require": ["exp", "iat", "aud"]},
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录已过期，请重新进入") from None
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户身份认证失败") from None

    return CurrentUser.model_validate(claims)


def encode_downstream_token(user_id: str, scope: str = "read", ttl: int = DOWNSTREAM_TTL_SECONDS) -> str:
    """签发调用 ai-service / edu-service 的下游业务令牌。

    ``user_id`` 必须来自已经过校验的会话上下文，不得由外部输入直接传入。
    """
    if scope not in ("read", "write"):
        raise ValueError("scope 只能是 read 或 write")
    settings = get_settings()
    now = int(time.time())
    payload = {
        "user_id": str(user_id),
        "sub": str(user_id),
        "role": "user",
        "scope": scope,
        "aud": DOWNSTREAM_AUDIENCES,
        "iss": "customer-service",
        "iat": now,
        "exp": now + ttl,
    }
    return jwt.encode(payload, key=_service_secret(), algorithm=settings.jwt_algorithm)
