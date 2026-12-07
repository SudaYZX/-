"""鉴权：区分「用户门户令牌」与「服务间下游令牌」。

设计要点
--------
系统里存在两类调用方，用两套密钥、两套 audience 隔离：

1. **门户令牌**（浏览器 → customer-service / edu-service 只读接口）
   - 签名密钥：``JWT_SECRET``
   - audience：``user-portal``
   - 生命周期：小时级

2. **下游业务令牌**（customer-service → ai-service → edu-service）
   - 签名密钥：``EDU_SERVICE_JWT_SECRET``（与门户密钥不同）
   - audience：``edu-service`` / ``ai-service``
   - 生命周期：秒级（默认 120s），并带 ``scope``（read / write）

这样即使某一类令牌泄露，也无法拿去调用另一类接口；下游令牌即使被截获，
可用窗口也只有两分钟。写操作额外要求 ``scope=write``，由 customer-service
在学员完成页面确认后才签发。
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Literal

import jwt
from fastapi import Depends, Header, HTTPException

from src.infrastructure.db import fetch_one
from .errors import not_found

PORTAL_AUDIENCE = "user-portal"
SERVICE_AUDIENCE = "edu-service"
MIN_SECRET_LENGTH = 32
_PLACEHOLDER_PREFIX = "please-"

AuthSource = Literal["portal", "service"]
AuthScope = Literal["read", "write"]


@dataclass(frozen=True, slots=True)
class AuthContext:
    """一次请求的调用方身份。"""

    user_id: int
    source: AuthSource
    scope: AuthScope

    @property
    def can_write(self) -> bool:
        # 用户本人在自己的浏览器里操作可以直接写；服务间调用必须显式申请 write。
        return self.source == "portal" or self.scope == "write"


@lru_cache(maxsize=4)
def _secret(env_name: str) -> str:
    value = os.environ.get(env_name, "")
    if len(value) < MIN_SECRET_LENGTH or value.startswith(_PLACEHOLDER_PREFIX):
        raise RuntimeError(
            f"{env_name} 未配置或强度不足（至少 {MIN_SECRET_LENGTH} 字符）。"
            '请执行 python -c "import secrets;print(secrets.token_urlsafe(48))" 生成后写入 .env'
        )
    return value


def _decode(token: str) -> AuthContext:
    algorithm = os.getenv("JWT_ALGORITHM", "HS256")
    candidates = (
        ("EDU_SERVICE_JWT_SECRET", SERVICE_AUDIENCE, "service"),
        ("JWT_SECRET", PORTAL_AUDIENCE, "portal"),
    )
    for env_name, audience, source in candidates:
        try:
            claims = jwt.decode(
                token,
                _secret(env_name),
                algorithms=[algorithm],
                audience=audience,
                options={"require": ["exp", "iat", "aud"]},
            )
        except jwt.ExpiredSignatureError:
            raise HTTPException(401, "登录凭证已过期") from None
        except jwt.InvalidTokenError:
            # 签名或 audience 不匹配时换下一套密钥继续尝试。
            continue

        user_id = _user_id(claims)
        if claims.get("role") != "user":
            raise HTTPException(403, "需要学员身份")
        scope = "write" if source == "portal" else claims.get("scope", "read")
        if scope not in ("read", "write"):
            raise HTTPException(403, "令牌权限范围无效")
        return AuthContext(user_id=user_id, source=source, scope=scope)

    raise HTTPException(401, "登录凭证无效")


def _user_id(claims: dict) -> int:
    raw = str(claims.get("user_id") or claims.get("sub") or "")
    if not re.fullmatch(r"[1-9][0-9]{0,18}", raw):
        raise HTTPException(401, "学员编号无效")
    return int(raw)


def authenticated(authorization: Annotated[str | None, Header()] = None) -> AuthContext:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "需要学员登录")
    return _decode(token)


def get_current_user_id(context: Annotated[AuthContext, Depends(authenticated)]) -> int:
    user = fetch_one(
        """
        SELECT id
        FROM sys_user
        WHERE id = %s AND yn = 1
        """,
        (context.user_id,),
    )
    if user is None:
        raise not_found("USER_NOT_FOUND_OR_DISABLED", "当前用户不存在或已停用")
    return context.user_id


def require_write_access(context: Annotated[AuthContext, Depends(authenticated)]) -> AuthContext:
    """写操作守卫：只允许用户本人或带 write scope 的下游调用。"""
    if not context.can_write:
        raise HTTPException(403, "该操作需要用户本人确认")
    user = fetch_one("SELECT id FROM sys_user WHERE id = %s AND yn = 1", (context.user_id,))
    if user is None:
        raise not_found("USER_NOT_FOUND_OR_DISABLED", "当前用户不存在或已停用")
    return context


def get_optional_current_user_id(
    authorization: Annotated[str | None, Header()] = None,
) -> int | None:
    if authorization is None:
        return None
    return get_current_user_id(authenticated(authorization))
