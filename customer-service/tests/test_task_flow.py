import unittest

from src.app.services.tasks import finish, transition


class TaskFlowTests(unittest.TestCase):
    def setUp(self):
        self.state = {"active":None, "suspended":[]}

    def say(self, text):
        return transition(self.state, {"text":text})

    def test_query_clarification_preserves_refund_reason(self):
        self.say("我要退款")
        self.say("ORD0000000116")
        self.assertIsNone(self.say("查一下学习进度"))
        self.assertIsNone(self.say("第一个班次"))
        self.assertNotIn("description", self.state["active"])
        self.assertIn("退款原因", self.say("继续办理")["text"])

    def test_stale_category_cannot_edit_new_task(self):
        self.say("我要退款")
        refund_id = self.state["active"]["id"]
        self.say("我要提交工单")
        transition(self.state, {"object_type":"task_category","task_id":refund_id,"object_id":"refund"})
        self.assertNotIn("category", self.state["active"])
        finish(self.state)
        self.assertEqual(refund_id, self.state["active"]["id"])

    def test_new_order_requires_explicit_choice(self):
        self.say("我要退款")
        self.say("ORD0000000116")
        reply = self.say("ORD0000000685")
        self.assertEqual(self.state["active"]["orderNo"], "ORD0000000116")
        self.assertEqual(reply["reply_type"], "CLARIFY")
        transition(self.state, reply["choices"][1])
        self.assertEqual(self.state["active"]["orderNo"], "ORD0000000685")

    def test_cancel_all_removes_suspended_tasks(self):
        self.say("我要退款")
        self.say("我要提交工单")
        self.say("取消所有任务")
        self.assertEqual({"active":None, "suspended":[]}, self.state)
