"""意图守卫测试。

覆盖历史 bug：「我想了解退款政策」曾被正则判成退款办理意图，
直接进入槽位收集，压根不会走大模型。
"""

from src.app.services.tasks import intent


def test_policy_question_never_starts_task():
    assert intent("我想了解退款政策") is None
    assert intent("退款规则是什么") is None
    assert intent("退款流程怎么走") is None
    assert intent("工单处理流程") is None
    assert intent("开课须知在哪里看") is None


def test_explicit_request_still_starts_task():
    assert intent("我要退款") == "refund"
    assert intent("我想退费") == "refund"
    assert intent("帮我申请退款") == "refund"
    assert intent("我要投诉") == "ticket"
    assert intent("我要提交工单") == "ticket"
    assert intent("取消订单") == "cancel_order"


def test_plain_query_is_not_a_task():
    assert intent("查一下我的学习进度") is None
    assert intent("帮我查订单") is None
    assert intent("今天天气怎么样") is None
