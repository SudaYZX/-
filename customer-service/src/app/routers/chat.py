"""会话相关路由：发消息、拉历史、切会话、回复进度、满意度评价、排队位次。"""

import asyncio
import json
from time import monotonic

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from src.app.dependecies import ChatServiceDep, UserRoleDep
from src.app.models.models import Conversation, Message
from src.app.schemas import ChatMessageRequest
from src.infrastructure.db import AsyncSessionFactory

router = APIRouter(prefix="/api/v1/chat", tags=["会话"])


class RatingRequest(BaseModel):
    score: int = Field(ge=1, le=5, description="满意度评分，1-5")
    comment: str | None = Field(default=None, max_length=500, description="可选文字评价")


@router.post("/messages", description="发送一条消息（写入轮次，由后台 Worker 调 AI）")
async def process_chat_endpoint(payload: ChatMessageRequest,
                                service: ChatServiceDep,
                                user_role: UserRoleDep):
    await service.process_chat_message(payload, user_role.user_id)


@router.get("/history", description="会话列表 + 指定会话的消息（分页）")
async def get_chat_history_endpoint(
        service: ChatServiceDep,
        user_role: UserRoleDep,
        conversation_id: str | None = Query(None, description="要查看的会话 ID，默认当前活跃会话"),
        limit: int = Query(120, ge=20, le=500, description="返回的消息条数上限"),
):
    return await service.get_chat_history(user_role.user_id, conversation_id, limit)


@router.post("/conversations")
async def new_conversation(service: ChatServiceDep, user: UserRoleDep):
    return await service.switch_conversation(user.user_id, None)


@router.post("/conversations/{conversation_id}/resume")
async def resume_conversation(conversation_id: str, service: ChatServiceDep, user: UserRoleDep):
    return await service.switch_conversation(user.user_id, conversation_id)


@router.post("/conversations/{conversation_id}/rating", description="对会话评分（1-5 分，可重复提交覆盖）")
async def rate_conversation(conversation_id: str,
                            payload: RatingRequest,
                            service: ChatServiceDep,
                            user: UserRoleDep):
    return await service.rate_conversation(
        user.user_id, conversation_id, payload.score, payload.comment)


@router.get("/queue", description="当前会话在人工队列中的位次")
async def queue_position(service: ChatServiceDep, user: UserRoleDep):
    return await service.current_queue(user.user_id)


def event(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.get("/messages/{message_id}/stream", description="回复进度推送（SSE）")
async def stream_reply(message_id: str, request: Request, user: UserRoleDep):
    """推送真实的处理阶段，而不是伪造逐字流式。

    ai-service 采用「结构化输出 + 完整校验」：模型必须先把整段回复生成完，
    才能跑事实比对与语义护栏。因此这里在等待期间只推送阶段状态，校验通过后
    一次性下发完整内容。之前按 14 个字符切片 + sleep 的做法会让首字延迟等于
    整段推理时间，看起来像打字机，实际并没有减少等待。
    """
    async with AsyncSessionFactory() as session:
        origin = await session.scalar(select(Message).join(Conversation).where(
            Conversation.user_id == user.user_id, Message.message_id == message_id,
            Message.role == "USER"))
        if origin is None:
            raise HTTPException(404, "消息不存在")
        conversation_id, after = origin.conversation_id, origin.id

    async def events():
        started = monotonic()
        yield event("status", {"stage": "received", "text": "已收到，正在理解您的问题…"})
        announced_query = False
        while monotonic() - started < 100 and not await request.is_disconnected():
            async with AsyncSessionFactory() as session:
                reply = await session.scalar(select(Message).where(
                    Message.conversation_id == conversation_id,
                    Message.id > after,
                    Message.role != "USER",
                ).order_by(Message.id).limit(1))
            if reply is None:
                if not announced_query and monotonic() - started > 1.2:
                    announced_query = True
                    yield event("status", {"stage": "querying", "text": "正在查询课程与订单数据…"})
                await asyncio.sleep(0.4)
                continue
            yield event("done", {"message_id": reply.message_id, "content": reply.content})
            return
        yield event("pending", {"text": "回复仍在处理中，稍后可在会话中查看。"})

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
