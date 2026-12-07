from typing import Annotated

from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Depends,Header

from src.app.schemas import CurrentUser
from src.app.services.admin import AdminService
from src.app.services.auth import authorized_user
from src.app.services.chat import ChatService
from src.infrastructure.db import get_async_session

SessionDep = Annotated[AsyncSession, Depends(get_async_session)]

def get_chat_service(session: SessionDep):
    return ChatService(session = session)

def get_admin_service(session: SessionDep):
    return AdminService(session = session)


def required_user_role(authorization: Annotated[str | None, Header()]) -> CurrentUser:
    return authorized_user(authorization, "user")


def required_staff_role(authorization: Annotated[str | None, Header()]) -> CurrentUser:
    return authorized_user(authorization, "staff")

def required_admin_role(authorization: Annotated[str | None, Header()]) -> CurrentUser:
    return authorized_user(authorization, "admin")

ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]
AdminServiceDep = Annotated[AdminService, Depends(get_admin_service)]

UserRoleDep = Annotated[CurrentUser, Depends(required_user_role)]
StaffRoleDep = Annotated[CurrentUser, Depends(required_staff_role)]
AdminRoleDep = Annotated[CurrentUser, Depends(required_admin_role)]

