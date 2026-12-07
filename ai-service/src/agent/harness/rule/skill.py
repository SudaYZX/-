from enum import StrEnum
from dataclasses import dataclass


class SkillCode(StrEnum):
    """
    领域分组(教育客服)
    """

    COURSE_SERVICE = "course_service"
    ORDER_SERVICE = "order_service"
    REFUND_SERVICE = "refund_service"
    TICKET_SERVICE = "ticket_service"
    LEARNING_SERVICE = "learning_service"
    POLICY_SERVICE = "policy_service"


@dataclass(slots=True, frozen=True)
class SkillDefinition:
    """定义技能包"""
    skill_code: SkillCode  # 技能属于哪个领域下
    description: str  # 技能包的描述
    tools: list[str]  # 技能包下的干活工具的名字
    guidance: list[str]  # 技能包的指导规则


class SkillCatalog:
    """
    职责：集中管理技能包
    """

    def __init__(self, skill_definitions: list[SkillDefinition]):
        self.skill_definitions = skill_definitions
        self.code_mapping = {skill.skill_code: skill for skill in skill_definitions}

    def get_skill_definitions(self) -> list[SkillDefinition]:
        return self.skill_definitions

    def get_skill_definition(self, skill_code: SkillCode) -> SkillDefinition:
        return self.code_mapping[skill_code]

    def get_skill_index(self) -> str:
        """
        职责：提供给LLM 推理当前任务属于哪个领域的必要信息
        """

        return "\n".join(f"{skill_definition.skill_code}: {skill_definition.description}" for skill_definition in
                         self.skill_definitions)


SKILL_CATALOG = SkillCatalog([
    SkillDefinition(SkillCode.COURSE_SERVICE, "课程搜索、课程介绍、在售班次与价格",
                    ["search_series", "get_series"],
                    ["按课程关键词搜索；介绍班次、价格、适用人群前须查询匹配课程的详情。"]),
    SkillDefinition(SkillCode.ORDER_SERVICE, "学员订单、课程明细和支付情况",
                    ["list_orders", "get_order"],
                    ["有订单号时直接查详情；缺少编号时列出本人的订单供选择。",
                     "只有待支付订单可以前往取消页面。"]),
    SkillDefinition(SkillCode.LEARNING_SERVICE, "本人已报名课程或班次的出勤、视频、作业、考试进度",
                    ["get_cohort_progress"],
                    ["提取课程名、班次名或期数作为关键词，分词用空格。未给名称时用空关键词查询自己的报名。",
                     "单一匹配直接回答。结果中 total 大于 1 时返回 CLARIFY 并展示本页课程和班次供选择；"
                     "不得自行挑选。零匹配时说明并请学员补充关键词。选择后用对应 cohort_id 查询进度。"]),
    SkillDefinition(SkillCode.REFUND_SERVICE, "个人退款记录、退款申请页面",
                    ["list_orders", "get_order", "list_refunds"],
                    ["用 list_refunds 查审批记录。申请退款前先查订单详情，供学员前往页面确认。"]),
    SkillDefinition(SkillCode.TICKET_SERVICE, "个人投诉、售后工单和工单进度",
                    ["list_orders", "get_order", "list_tickets"],
                    ["用 list_tickets 查工单进度；提交请求须确认对应订单并由学员操作。"]),
    SkillDefinition(SkillCode.POLICY_SERVICE, "退款政策、开课规则和平台帮助",
                    ["search_knowledge"],
                    ["先检索政策资料。若来源为演示规则，回复必须注明‘演示规则’。",
                     "资料没有说明的条款请如实告知。"]),
])
