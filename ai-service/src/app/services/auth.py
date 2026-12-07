"""令牌校验。

ai-service 会收到两类调用：

- **门户令牌**（浏览器 → ``/admin/*``、``/knowledge/*`` 观测与知识库接口），
  密钥 ``JWT_SECRET``，``aud=user-portal``，带 ``role``（admin / staff / user）。
- **下游业务令牌**（customer-service → ``/internal/v1/agent/runs``），
  密钥 ``EDU_SERVICE_JWT_SECRET``，``aud=ai-service``，带 ``scope``。

两套密钥分离后，即使门户密钥泄露也拿不到内部推理接口的调用权限。
"""

import jwt
from fastapi import HTTPException, status

from src.app.schemas import CurrentUser
from src.common.settings import get_settings

PORTAL_AUDIENCE = "user-portal"
SERVICE_AUDIENCE = "ai-service"
MIN_SECRET_LENGTH = 32
_PLACEHOLDER_PREFIX = "please-"


def _secret(name: str, value: str) -> str:
    if len(value) < MIN_SECRET_LENGTH or value.startswith(_PLACEHOLDER_PREFIX):
        raise RuntimeError(
            f"{name} 未配置或强度不足（至少 {MIN_SECRET_LENGTH} 字符）。"
            '请执行 python -c "import secrets;print(secrets.token_urlsafe(48))" 生成后写入 .env'
        )
    return value


def get_authorized_user(authorization: str | None, required_role: str) -> CurrentUser:
    """解析当前用户并校验接口要求的身份。"""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer Token 必须提供")

    current_user = decode_token(authorization.split(" ", 1)[1])
    if current_user.role != required_role:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="当前用户没有接口访问权限")
    return current_user


def decode_token(access_token: str) -> CurrentUser:
    settings = get_settings()
    candidates = (
        ("JWT_SECRET", settings.jwt_secret, PORTAL_AUDIENCE),
        ("EDU_SERVICE_JWT_SECRET", settings.edu_service_jwt_secret, SERVICE_AUDIENCE),
    )
    for name, secret, audience in candidates:
        try:
            claims = jwt.decode(
                access_token,
                _secret(name, secret),
                algorithms=[settings.jwt_algorithm],
                audience=audience,
                options={"require": ["exp", "iat", "aud"]},
            )
        except jwt.ExpiredSignatureError:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录凭证已过期") from None
        except jwt.InvalidTokenError:
            continue
        return CurrentUser.model_validate({**claims, "access_token": access_token})

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录凭证无效")
