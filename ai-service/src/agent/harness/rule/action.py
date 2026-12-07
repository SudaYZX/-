from enum import StrEnum
from dataclasses import dataclass
from typing import Any


class ActionCode(StrEnum):
    CANCEL_ORDER = "cancel_order"  # 取消订单
    SUBMIT_TICKET = "submit_ticket"  # 提交工单
    APPLY_REFUND = "apply_refund"  # 申请退款


@dataclass(slots=True, frozen=True)
class ActionDefinition:
    """
    定义按钮信息
    """
    action_code: ActionCode
    label: str
    description: str
    path_template: str

    def build_page(self, resource_id: str) -> dict[str, Any]:
        return {
            "label": self.label,
            "description": self.description,
            "href": self.path_template.format(resource_id=resource_id)
        }


class ActionCatalog:
    """
    集中管理按钮信息
    """

    def __init__(self, action_definitions: list[ActionDefinition]):
        self.action_definitions = {action_definition.action_code: action_definition for action_definition in
                                   action_definitions}

    def get_action_definition(self, action_code: ActionCode) -> ActionDefinition | None:
        return self.action_definitions.get(action_code)

    def get_action_index(self) -> str:
        """
        职责：返回给LLM根据任务确定按钮的上下文信息
        """

        return "\n".join(f"{action_definition.action_code}: {action_definition.description}" for action_definition in
                         self.action_definitions.values())


ACTION_CATALOG = ActionCatalog(
    action_definitions=[
        ActionDefinition(
            action_code=ActionCode.CANCEL_ORDER,
            label="前往取消订单",
            description="进入订单页面核对状态并确认取消",
            path_template="/me/orders/{resource_id}/cancel",  # /me/orders/ORDER_001/cancel
        ),
        ActionDefinition(
            action_code=ActionCode.SUBMIT_TICKET,
            label="前往提交工单",
            description="进入工单页面确认关联订单并填写问题",
            path_template="/me/orders/{resource_id}/ticket",
        ),
        ActionDefinition(
            action_code=ActionCode.APPLY_REFUND,
            label="申请退款",
            description="进入订单页面核对明细并填写退款申请",
            path_template="/me/orders/{resource_id}/refund",
        )
    ]
)
