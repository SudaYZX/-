"""
路由客服管理员前端请求
功能服务统一交给admin_service
"""
from typing import Any

from fastapi import APIRouter

from src.app.dependecies import AdminServiceDep, StaffRoleDep, AdminRoleDep
from src.app.schemas import ReplyRequest

router = APIRouter(prefix="/api/v1", tags=["管理端对应的路由"])


@router.get('/handoffs',description="查询有效状态的工单列表信息返回前端")
async def get_handoffs_endpoint(
        service : AdminServiceDep,
        staff : StaffRoleDep  # 当前客服身份
):
    handoffs = await service.get_handoffs()
    return [{"id": h.id, "user_id": h.user_id, "summary": h.summary, "status": h.status,
             "staff_id": h.staff_id, "conversation_id": h.conversation_id, "created_at": h.created_at,
             "is_mine": h.staff_id == staff.user_id} for h in handoffs]


@router.get('/handoffs/{handoff_id}/messages',description="查询指定工单下对应会话下的消息返回显示到前端")
async def get_handoffs_messages_endpoint(
        handoff_id : str,
        service : AdminServiceDep,
        _ : StaffRoleDep#只做客服身份校验
):
    return await service.get_handoffs_messages(handoff_id)


@router.post('/handoffs/{handoff_id}/accept',description="客服接收指定工单id的工单")
async def accept_handoff_endpoint(
        handoff_id : str,
        service : AdminServiceDep,
        staff_role : StaffRoleDep
):
    await service.accept_handoff(handoff_id, staff_role.user_id)

@router.post('/handoffs/{handoff_id}/messages',description="客服回复")
async def reply_message_endpoint(
        handoff_id : str,
        payload : ReplyRequest,
        service : AdminServiceDep,
        staff : StaffRoleDep
):
    await service.reply_message(handoff_id, payload, staff.user_id)


@router.post('/handoffs/{handoff_id}/resolve',description="客服点击结束工单")
async def resolve_handoff_endpoint(
        handoff_id : str,
        service : AdminServiceDep,
        staff : StaffRoleDep
):
    await service.resolve_handoff(handoff_id, staff.user_id)



# 管理员端,这里返回显示工单对应信息
@router.get("/admin/metrics")
async def get_metric_endpoint(
        service: AdminServiceDep,
        _: AdminRoleDep  # 只做校验

) -> dict[str, Any]:
    return await service.get_metric()




















