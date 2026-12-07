"""会话级办理草稿。

职责边界（重要）
----------------
这个模块只负责**确定性的流程控制**：起任务、收槽位、切任务、恢复、取消、出确认页。
它不做语义理解 —— 语义理解交给 ai-service 的 Agent。

历史问题：``intent()`` 的正则会把「我想**了解**退款**政策**」判成退款意图，
直接进入槽位收集，压根不会走大模型，而且没有兜底。现在加了一道
``_is_policy_question`` 守卫：只要句子里出现政策类名词，就交还给 Agent 回答，
不再误起办理流程。
"""

import re
from copy import deepcopy
from uuid import uuid4

from sqlalchemy import select

from src.app.models.models import ConversationState

NAMES = {"refund": "退款申请", "ticket": "服务工单", "cancel_order": "取消订单"}
CATEGORIES = {
    "refund": {"personal_reason": "个人原因", "course_unsatisfied": "课程不满意",
               "schedule_conflict": "时间冲突", "duplicate_purchase": "重复购买"},
    "ticket": {"after_sales": "售后", "complaint": "投诉", "refund": "退款工单"},
}
ORDER_NO = re.compile(r"ORD[0-9]{10,20}(?![0-9])", re.I)
CANCEL = {"取消", "算了", "不办了", "取消任务", "取消申请", "取消当前任务"}
RESUME = {"继续", "恢复", "继续办理", "恢复任务"}
QUERIES = ("查询", "查下", "查一下", "帮我查", "学习进度", "课程咨询", "转人工", "处理进度", "退款进度", "退款政策", "有哪些课程", "查订单", "看一下", "学到哪", "怎么退款", "如何退款")

# 出现这些词说明用户在「问规则」，不是在「要办理」，必须交给 Agent 回答。
POLICY_HINTS = ("政策", "规则", "流程", "制度", "条款", "须知", "说明")

REFUND_PATTERN = re.compile(r"(申请|我要|想要?|办理|帮我|需要|要求).{0,4}(退款|退费|退课)|^(退款|退费|退课)$")
TICKET_PATTERN = re.compile(r"(提交|创建|发起|开个|我要|申请|办理).{0,5}(工单|投诉)|我要投诉")
CANCEL_ORDER_PATTERN = re.compile(r"取消.{0,3}订单")


async def load_state(session, conversation_id):
    row = await session.scalar(select(ConversationState).where(
        ConversationState.conversation_id == conversation_id))
    return row, deepcopy(row.state) if row else {"active": None, "suspended": []}


def store_state(session, conversation_id, row, state):
    if row is None:
        session.add(ConversationState(conversation_id=conversation_id, state=state))
    else:
        row.state = state


def finish(state):
    state["active"] = state["suspended"].pop() if state["suspended"] else None


def next_slot(task):
    if task.get("candidate_order"):
        return "candidate_order"
    for key in ("orderNo", "description", "category"):
        if key == "category" and task["kind"] == "cancel_order":
            continue
        if not task.get(key):
            return key
    return None


def prompt(task):
    kind = task["kind"]
    if task.get("candidate_order"):
        return {"reply_type":"CLARIFY", "text":"刚提供的订单号与办理中的订单不同。请选择要继续办理的订单。",
                "choices":[{"object_type":"confirm_order", "object_id":number, "task_id":task["id"], "label":number}
                           for number in [task["orderNo"],task["candidate_order"]]]}
    slot = next_slot(task)
    reply = {"reply_type": "CLARIFY"}
    if slot == "orderNo":
        reply["text"] = f"办理{NAMES[kind]}需要关联订单。请发给我 ORD 开头的订单号。"
    elif slot == "description":
        question = {"refund": "请说明退款原因。", "ticket": "请描述需要客服处理的问题。", "cancel_order": "请说明取消订单的原因。"}
        reply["text"] = question[kind]
    elif slot == "category":
        reply["text"] = "请选择" + NAMES[kind] + "的类型。"
        reply["choices"] = [{"object_type":"task_category", "object_id":value, "task_id":task["id"], "label":label}
                            for value, label in CATEGORIES[kind].items()]
    else:
        reply.update(reply_type="ANSWER", text=f"请核对订单 {task['orderNo']} 的{NAMES[kind]}并在页面确认。",
                     page_action={"task_id":task["id"], "label":"核对并办理"})
    return reply


def _is_policy_question(text: str) -> bool:
    """用户在问规则/政策，而不是要求办理。"""
    return any(hint in text for hint in POLICY_HINTS)


def intent(text):
    """判定用户是否要发起一项办理任务。

    只在「明确的办理请求」上返回 kind，其余一律返回 None 交给 Agent。
    """
    if _is_policy_question(text):
        return None
    if TICKET_PATTERN.search(text):
        return "ticket"
    if REFUND_PATTERN.search(text):
        return "refund"
    if CANCEL_ORDER_PATTERN.search(text):
        return "cancel_order"
    return None


def transition(state, content):
    text = str(content.get("text", "")).strip().rstrip("。！")
    task = state["active"]
    if task and task.get("submission"):
        return prompt(task) | {"text": "正在核实上次提交，请在确认页重试以取得回执。"}
    if task and text in {"取消全部任务", "取消所有任务"}:
        state.update(active=None, suspended=[])
        return {"reply_type":"ANSWER", "text":"已取消所有未提交的办理任务。"}
    if task and text in CANCEL:
        finish(state)
        reply = prompt(state["active"]) if state["active"] else {"reply_type":"ANSWER","text":""}
        reply["text"] = "已取消本次办理。" + reply["text"]
        return reply
    if task and text in RESUME:
        task.pop("query_pending", None)
        return prompt(task)
    object_type = content.get("object_type")
    if task and object_type == "confirm_order":
        if (content.get("task_id") == task["id"] and task.get("candidate_order")
                and content.get("object_id") in (task["orderNo"], task["candidate_order"])):
            task["orderNo"] = content["object_id"]
            task.pop("candidate_order")
        return prompt(task)
    if object_type == "start_task":
        text = NAMES.get(content.get("kind"), "") + " " + str(content.get("object_id", ""))
    kind = intent(text)
    if object_type == "start_task" and content.get("kind") in NAMES:
        kind = content["kind"]
    if task and task.get("query_pending") and not kind and object_type != "task_category":
        return None
    if task and object_type == "task_category":
        if content.get("task_id") == task["id"] and content.get("object_id") in CATEGORIES.get(task["kind"], {}):
            task["category"] = content["object_id"]
        return prompt(task)
    if not kind and (not task or object_type == "cohort" or any(word in text for word in QUERIES)):
        if task:
            task["query_pending"] = True
        return None
    if kind and (not task or kind != task["kind"]):
        if task:
            state["suspended"].append(task)
        task = {"kind":kind, "id":str(uuid4())}
        state["active"] = task
    task.pop("query_pending", None)
    order = ORDER_NO.search(text or str(content.get("object_id", "")))
    slot = next_slot(task)
    if order:
        candidate = order.group().upper()
        if task.get("orderNo") and task["orderNo"] != candidate:
            task["candidate_order"] = candidate
        else:
            task["orderNo"] = candidate
    categories = CATEGORIES.get(task["kind"], {})
    for code, label in categories.items():
        if label in text:
            task["category"] = code
            break
    if not kind and not order and slot == "description" and text:
        task["description"] = text[:2000]
    elif kind and ("因为" in text or "，" in text):
        detail = text.split("因为", 1)[-1] if "因为" in text else text.split("，", 1)[0]
        if detail and not intent(detail) and not ORDER_NO.search(detail):
            task["description"] = detail[:2000]
    return prompt(task)
