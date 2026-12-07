import re
from langchain_core.tools import tool
from langchain.tools import ToolRuntime
from langchain.messages import ToolMessage
from typing import Annotated

from langgraph.types import Command

from src.agent.harness.rule.skill import SKILL_CATALOG
from src.agent.harness.run.context import AgentRunContext
from src.app.services.admin import search_kb
from src.common.utils import normalized_resource_id
from src.infrastructure.client import EducationClient
from src.agent.harness.tools.executor import tool_executor


async def business_query(runtime, name, path, arguments, params=None):
    client = EducationClient(access_token=runtime.context.access_token)
    return await tool_executor.execute_tool(
        runtime, name, arguments, lambda: client.get_json(path, query_params=params)
    )


@tool
async def search_series(query: str, runtime: ToolRuntime[AgentRunContext], page: int = 1) -> str:
    """按课程名称关键词搜索在售课程，返回系列编号和分页结果。"""
    params = {"query": query, "page": page}
    return await business_query(runtime, "search_series", "/products", params, params)


@tool
async def get_series(series_id: int, runtime: ToolRuntime[AgentRunContext]) -> str:
    """用课程系列编号查询课程内容、适用人群、可报名班次和价格。"""
    return await business_query(runtime, "get_series", f"/products/{series_id}", {"series_id": series_id})


@tool
async def list_orders(runtime: ToolRuntime[AgentRunContext], page: int = 1) -> str:
    """列出当前学员的教育订单，包含订单号、状态和金额。"""
    return await business_query(runtime, "list_orders", "/orders", {"page": page}, {"page": page})


@tool
async def get_order(order_id: str, runtime: ToolRuntime[AgentRunContext]) -> str:
    """按 ORD 开头的完整订单号查询学员订单、报名明细、支付和退款汇总。"""
    order_id = normalized_resource_id(order_id)
    if not re.fullmatch(r"ORD[0-9]{10,20}", order_id):
        return await tool_executor.execute_tool(runtime, "get_order", {"order_id": order_id},
                                                invalid_order_number)
    return await business_query(runtime, "get_order", f"/orders/{order_id}", {"order_id": order_id})


async def invalid_order_number():
    return {"success": False, "code": "INVALID_ORDER_NO", "message": "请输入完整的 ORD 订单号", "data": None}


@tool
async def get_cohort_progress(runtime: ToolRuntime[AgentRunContext], query: str = "",
                              cohort_id: int | None = None, page: int = 1) -> str:
    """按课程或班次关键词查询我的学习进度，可用空格分隔关键词。只有学员提供或选中班次编号时才传 cohort_id。"""
    params = {"query": query, "page": page}
    if cohort_id is not None:
        params["cohort_id"] = cohort_id
    return await business_query(runtime, "get_cohort_progress", "/learning/progress", params, params)


@tool
async def list_refunds(runtime: ToolRuntime[AgentRunContext], page: int = 1) -> str:
    """查询当前学员的退款记录与审批状态。"""
    return await business_query(runtime, "list_refunds", "/after-sales", {"page": page}, {"kind": "refund", "page": page})


@tool
async def list_tickets(runtime: ToolRuntime[AgentRunContext], page: int = 1) -> str:
    """查询当前学员的工单记录与处理状态。"""
    return await business_query(runtime, "list_tickets", "/after-sales", {"page": page}, {"kind": "ticket", "page": page})


@tool
async def load_skill(
        skill_code: Annotated[str, "用户当前问题最相关的领域码"],
        runtime: ToolRuntime[AgentRunContext],
) -> Command:
    """
    加载与用户问题对应的客服领域技能。
    用户问题属于某个领域，或用户问题切换到另一个领域时调用。
    加载后返回该领域技能的处理指引。
    """
    skill_definition = SKILL_CATALOG.get_skill_definition(skill_code)
    skill_guidance = "\n".join(
        f"{index}. {guidance}" for index, guidance in enumerate(skill_definition.guidance, start=1))
    return Command(
        update={
            "skill_code": skill_code,
            "messages": [ToolMessage(
                content=f"已经加载领域技能{skill_code}下的领域码，且该领域下的领域技能规则是{skill_guidance}",
                tool_call_id=runtime.tool_call_id)]
        }
    )



@tool
async def search_knowledge(
        query: Annotated[str, "需要查询的平台规则、服务政策或帮助说明"],
        runtime: ToolRuntime[AgentRunContext]
) -> str:
    """
    查询平台知识内容。
    用户询问售后规则、服务政策时调用。
    该工具不用于查询订单、课程、学习进度等实时业务数据。
    """
    return await tool_executor.execute_tool(
        runtime=runtime,
        tool_name="search_knowledge",
        tool_arguments={"query": query},
        operate=lambda: search_kb(query)
    )
