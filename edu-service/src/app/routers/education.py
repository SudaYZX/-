"""面向客服工具与学员门户的适配层（BFF）。

这一层把内部业务 router 的返回值统一包装成
``{"success", "code", "message", "data"}``，并把时间统一转成 UTC，
供 ai-service 的工具与前端直接消费。
"""

import re
from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from ..dependencies import AuthContext, get_current_user_id, require_write_access
from . import courses, enrollments, orders, payments, support_tasks, tickets

router = APIRouter(prefix="/api/v1")
User = Annotated[int, Depends(get_current_user_id)]
WriteUser = Annotated[AuthContext, Depends(require_write_access)]


def utc_dates(data):
    if isinstance(data, list):
        return [utc_dates(item) for item in data]
    if isinstance(data, dict):
        return {key: utc_dates(value) for key, value in data.items()}
    if isinstance(data, str) and re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", data):
        local = datetime.fromisoformat(data).replace(tzinfo=timezone(timedelta(hours=8)))
        return local.astimezone(timezone.utc).isoformat()
    return data


def result(payload):
    return {"success": True, "code": "OK", "message": payload["message"], "data": utc_dates(payload["data"])}


@router.get("/products")
def search_series(user: User, query: str = "", page: int = Query(1, ge=1)):
    return result(courses.list_series(keyword=query, current_user_id=user, page_no=page))


@router.get("/products/{series_id}")
def series_detail(series_id: int, user: User):
    series = courses.get_series_detail(series_id)
    series["data"]["cohorts"] = courses.list_series_cohorts(series_id)["data"]
    return result(series)


@router.get("/orders")
def list_orders(user: User, page: int = Query(1, ge=1)):
    return result(orders.list_orders(user, page_no=page))


@router.get("/orders/{order_no}")
def order_detail(order_no: str, user: User):
    if not re.fullmatch(r"ORD[0-9]{10,20}", order_no):
        return {"success": False, "code": "INVALID_ORDER_NO", "message": "请提供有效订单号", "data": None}
    return result(orders.get_order_by_no(order_no, user))


@router.get("/learning/progress")
def learning_progress(
    user: User,
    query: str = Query("", max_length=120),
    cohort_id: int | None = Query(None, gt=0),
    page: int = Query(1, ge=1),
):
    if cohort_id is not None:
        return result(enrollments.get_my_cohort_progress(cohort_id, user))
    matches = enrollments.list_my_cohorts(user, keyword=query, page_no=page, page_size=10)
    candidates = matches["data"]
    if candidates["total"] != 1 or not candidates["list"]:
        return result(matches)
    cohort = candidates["list"][0]
    progress = enrollments.get_my_cohort_progress(cohort["cohortId"], user)
    progress["data"].update(cohort)
    return result(progress)


@router.get("/after-sales")
def after_sales(user: User, kind: str = Query(pattern="^(refund|ticket)$"), page: int = Query(1, ge=1)):
    lookup = payments.list_refund_requests if kind == "refund" else tickets.list_service_tickets
    return result(lookup(user, page_no=page))


@router.get("/orders/{order_no}/refunds")
def order_refunds(order_no: str, user: User):
    if not re.fullmatch(r"ORD[0-9]{10,20}", order_no):
        raise HTTPException(422, "订单号无效")
    return result(support_tasks.order_refunds(order_no, user))


@router.post("/support-tasks/{task_id}/confirm")
def confirm_task(task_id: UUID, body: support_tasks.Confirmation, auth: WriteUser):
    """写操作：必须由用户本人在页面确认，或由 customer-service 持 write scope 调用。"""
    return support_tasks.confirm(task_id, body, auth.user_id)["data"]
