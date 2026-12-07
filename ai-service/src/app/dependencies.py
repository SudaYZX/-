import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.agent.agent import create_ai_agent
from src.agent.harness.run.execute import AgentExecute
from src.app.schemas import CurrentUser
from src.app.services.admin import AdminService
from src.common.settings import get_settings
from src.infrastructure.db import get_async_session
from src.app.services.auth import get_authorized_user

SessionDep = Annotated[AsyncSession, Depends(get_async_session)]


def require_user(authorization: Annotated[str | None, Header()] = None) -> CurrentUser:
    return get_authorized_user(authorization, "user")


def require_admin(authorization: Annotated[str | None, Header()] = None) -> CurrentUser:
    return get_authorized_user(authorization, "admin")


def require_internal_service(token: Annotated[str | None, Header(alias="X-Internal-Service-Token")] = None):
    """只允许 Customer Service 调用内部接口。使用常量时间比较，避免时序侧信道。"""
    expected = get_settings().internal_service_token
    if not token or not secrets.compare_digest(token, expected):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无效的内部访问令牌")


def get_agent_executor(session: SessionDep, request: Request) -> AgentExecute:
    return AgentExecute(session, agent=request.app.state.agent)  # 从共享的fastapi实例对象的state容器获取到的。


def get_admin_service(session: SessionDep) -> AdminService:
    return AdminService(session)


UserDep = Annotated[CurrentUser, Depends(require_user)]
AdminDep = Annotated[CurrentUser, Depends(require_admin)]

AgentExecuteDep = Annotated[AgentExecute, Depends(get_agent_executor)]

AdminServiceDep = Annotated[AdminService, Depends(get_admin_service)]
