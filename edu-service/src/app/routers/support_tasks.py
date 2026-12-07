"""客服办理任务的确认与幂等回执。

同一笔任务（``user_id + task_id``）重复提交时，只要提交内容一致，就返回第一次
生成的回执，不会重复创建退款 / 工单 / 取消订单。
"""

import hashlib
import json
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from src.infrastructure.db import fetch_all, fetch_one, transaction
from ..dependencies import AuthContext, get_current_user_id, require_write_access
from ..errors import bad_request, conflict, not_found
from ..response import ok
from .orders import OrderCancelRequest, cancel_order
from .payments import RefundRequestCreateRequest, create_refund_request
from .tickets import ServiceTicketCreateRequest, create_service_ticket

router = APIRouter(prefix="/api/v1/support-tasks", tags=["support-tasks"])
User = Annotated[int, Depends(get_current_user_id)]
WriteUser = Annotated[AuthContext, Depends(require_write_access)]


class Confirmation(BaseModel):
    kind: Literal["refund", "ticket", "cancel_order"]
    orderNo: str = Field(pattern=r"^ORD[0-9]{10,20}$")
    category: str = ""
    description: str = Field(max_length=2000)
    itemId: int | None = Field(default=None, gt=0)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    refundId: int | None = Field(default=None, gt=0)


def fingerprint_of(body: Confirmation) -> str:
    """用规范化字符串计算指纹。

    不能直接用 ``model_dump_json()``：``Decimal`` 的序列化结果会随 Pydantic
    版本在 ``100.00`` / ``100.0`` 之间变化，字段顺序也依赖声明顺序，会导致同一笔
    提交被误判为"内容已变更"。
    """
    parts = [
        body.kind,
        body.orderNo.upper(),
        body.category or "",
        body.description.strip(),
        "" if body.itemId is None else str(body.itemId),
        "" if body.amount is None else f"{body.amount:.2f}",
        "" if body.refundId is None else str(body.refundId),
    ]
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


@router.get("/orders/{order_no}/refunds")
def order_refunds(order_no: str, user: User):
    rows = fetch_all(
        """SELECT r.id AS refundId, r.refund_no AS refundNo, r.order_item_id AS itemId
           FROM refund_request r JOIN `order` o ON o.id=r.order_id
           WHERE o.order_no=%s AND o.user_id=%s AND r.user_id=%s ORDER BY r.id DESC""",
        (order_no, user, user),
    )
    return ok(rows)


@router.post("/{task_id}/confirm")
def confirm(task_id: UUID, body: Confirmation, auth: WriteUser):
    user = auth.user_id
    fingerprint = fingerprint_of(body)
    with transaction() as cursor:
        key = (user, str(task_id))
        cursor.execute(
            """INSERT INTO support_task_receipt (user_id, task_id, fingerprint) VALUES (%s,%s,%s)
               ON DUPLICATE KEY UPDATE task_id=task_id""",
            (*key, fingerprint),
        )
        cursor.execute(
            "SELECT fingerprint,result FROM support_task_receipt WHERE user_id=%s AND task_id=%s FOR UPDATE",
            key,
        )
        receipt = cursor.fetchone()
        if receipt["fingerprint"] != fingerprint:
            raise conflict("TASK_CHANGED", "此任务已用其他内容确认，请查看原回执")
        if receipt["result"]:
            return json.loads(receipt["result"])

        order = fetch_one(
            "SELECT id FROM `order` WHERE order_no=%s AND user_id=%s FOR UPDATE",
            (body.orderNo, user),
        )
        if order is None:
            raise not_found("ORDER_NOT_FOUND", "订单不存在")

        if body.kind == "cancel_order":
            result = cancel_order(OrderCancelRequest(reason=body.description), order["id"], user)
        else:
            item = fetch_one(
                "SELECT id,student_id FROM order_item WHERE id=%s AND order_id=%s AND user_id=%s FOR UPDATE",
                (body.itemId, order["id"], user),
            )
            if item is None:
                raise not_found("ORDER_ITEM_NOT_FOUND", "请选择该订单中的课程明细")
            if body.kind == "refund":
                if body.amount is None or not body.description.strip():
                    raise bad_request("MISSING_REFUND_FIELDS", "请补全退款金额和原因")
                result = create_refund_request(
                    RefundRequestCreateRequest(
                        refundType=body.category,
                        refundReason=body.description,
                        applyAmount=body.amount,
                    ),
                    item["id"],
                    user,
                )
            else:
                result = create_service_ticket(
                    ServiceTicketCreateRequest(
                        ticketType=body.category,
                        priorityLevel="medium",
                        ticketSource="customer_service",
                        title=body.description[:100],
                        ticketContent=body.description,
                        studentId=item["student_id"],
                        orderItemId=item["id"],
                        refundRequestId=body.refundId,
                    ),
                    user,
                )

        cursor.execute(
            "UPDATE support_task_receipt SET result=%s WHERE user_id=%s AND task_id=%s",
            (json.dumps(result, ensure_ascii=False), *key),
        )
        return result
