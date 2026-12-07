from decimal import Decimal
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from src.app.dependecies import ChatServiceDep, UserRoleDep
from src.app.models.models import Conversation, Message
from src.app.services import tasks
from src.app.services.auth import encode_downstream_token
from src.common.settings.settings import get_settings

router = APIRouter(prefix="/api/v1/chat/tasks", tags=["学员业务办理"])


class Selection(BaseModel):
    itemId: int | None = Field(default=None, gt=0)
    amount: Decimal | None = Field(default=None, gt=0, decimal_places=2, max_digits=12)
    refundId: int | None = Field(default=None, gt=0)


async def active_task(service, user_id, task_id):
    conversation = await service._session.scalar(select(Conversation).where(
        Conversation.user_id == user_id, Conversation.mode == "AI").with_for_update())
    if conversation is None:
        raise HTTPException(409, "当前会话不能办理该任务")
    row, state = await tasks.load_state(service._session, conversation.id)
    task = state["active"]
    if not task or task["id"] != str(task_id) or tasks.next_slot(task):
        raise HTTPException(409, "此办理页已失效，请回到对话继续办理")
    return conversation, row, state, task


async def business(user_id, path, body=None):
    """调用 edu-service。

    ``body`` 为空表示只读查询，签发 read scope；带 body 表示写操作，
    只在学员已经完成页面确认后才会走到这里，签发 write scope。
    """
    base = get_settings().edu_service_url.rstrip("/")
    scope = "read" if body is None else "write"
    headers = {"Authorization": "Bearer " + encode_downstream_token(user_id, scope=scope)}
    try:
        async with httpx.AsyncClient(timeout=12, trust_env=False) as client:
            if body is None:
                response = await client.get(base + path, headers=headers)
            else:
                response = await client.post(base + path, headers=headers, json=body)
        data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "暂未收到业务结果，请重试") from exc
    if not response.is_success:
        detail = data.get("detail", "业务请求失败")
        raise HTTPException(response.status_code, detail if isinstance(detail,str) else "请检查填写内容")
    if body is None:
        if not data["success"]:
            raise HTTPException(404, data["message"])
        return data["data"]
    return data


@router.get("/{task_id}")
async def preview(task_id: UUID, service: ChatServiceDep, user: UserRoleDep):
    _, _, _, task = await active_task(service, user.user_id, task_id)
    path = "/orders/" + task["orderNo"]
    order = await business(user.user_id, path)
    refunds = await business(user.user_id, path+"/refunds") if task["kind"]=="ticket" and task["category"]=="refund" else []
    return {"task":task, "order":order, "refunds":refunds}


async def previous_receipt(service, user_id, task_id):
    return await service._session.scalar(select(Message.content).join(Conversation).where(
        Message.message_id == "receipt_" + str(task_id), Conversation.user_id == user_id))


@router.post("/{task_id}/confirm")
async def confirm(task_id: UUID, selection: Selection, service: ChatServiceDep, user: UserRoleDep):
    session = service._session
    saved = await previous_receipt(service, user.user_id, task_id)
    if saved:
        return saved
    try:
        conversation, row, state, task = await active_task(service, user.user_id, task_id)
    except HTTPException:
        saved = await previous_receipt(service, user.user_id, task_id)
        if saved:
            return saved
        raise
    if not task.get("submission"):
        task["submission"] = {"kind":task["kind"], "orderNo":task["orderNo"],
                              "category":task.get("category",""), "description":task["description"],
                              **selection.model_dump(mode="json")}
        tasks.store_state(session, conversation.id, row, state)
        await session.commit()
        # Lock again so that concurrent retries converge on one chat receipt.
        return await confirm(task_id, selection, service, user)
    try:
        result = await business(user.user_id, f"/support-tasks/{task_id}/confirm", task["submission"])
    except HTTPException as exc:
        if 400 <= exc.status_code < 500:
            task.pop("submission")
            tasks.store_state(session, conversation.id, row, state)
            await session.commit()
        raise
    number = result.get("refundNo") or result.get("ticketNo")
    text = f"{tasks.NAMES[task['kind']]}已提交，编号 {number}。可在对话中查询处理进度。" if number else f"订单 {task['orderNo']} 已取消。"
    tasks.finish(state)
    reply = tasks.prompt(state["active"]) if state["active"] else {"reply_type":"ANSWER", "text":""}
    reply.update(text=text + reply["text"], receipt=result)
    tasks.store_state(session, conversation.id, row, state)
    service.save_ai_reply(conversation, reply, message_id="receipt_" + str(task_id))
    await session.commit()
    return reply
