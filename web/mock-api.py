"""前端联调用的最小 Mock API（不需要数据库）。

用途：只改前端时，不启动三个后端也能把页面跑起来。

    python mock-api.py --role customer  --port 8099
    python mock-api.py --role education --port 8098
    python mock-api.py --role agent     --port 8097

然后在另一个窗口：
    EDU_LOCAL_SESSION_KEY=dev-secret \\
    CUSTOMER_SERVICE_URL=http://127.0.0.1:8099 \\
    EDU_SERVICE_URL=http://127.0.0.1:8098 \\
    AI_SERVICE_URL=http://127.0.0.1:8097 \\
    npm run dev

返回结构与真实后端保持一致，仅数据为示例。
"""

import argparse
import json
import re
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

NOW = datetime.now(timezone.utc)


def iso(minutes_ago: int = 0) -> str:
    return (NOW - timedelta(minutes=minutes_ago)).isoformat()


CONVERSATIONS = [
    {"id": "con_demo_1", "startedAt": iso(48), "lastActiveAt": iso(2), "mode": "AI",
     "title": "我在 Python 全栈第 5 期的学习进度怎么样", "active": True},
    {"id": "con_demo_2", "startedAt": iso(1400), "lastActiveAt": iso(1380), "mode": "CLOSED",
     "title": "帮我查下订单 ORD0000000116", "active": False},
    {"id": "con_demo_3", "startedAt": iso(2900), "lastActiveAt": iso(2860), "mode": "CLOSED",
     "title": "退款什么时候到账", "active": False},
]

MESSAGES = [
    {"id": 1, "message_id": "m1", "role": "USER", "created_at": iso(50),
     "conversation_id": "con_demo_1", "content": {"text": "你好，我想问下我的学习进度"}},
    {"id": 2, "message_id": "m2", "role": "AI", "created_at": iso(49),
     "conversation_id": "con_demo_1",
     "content": {"text": "你好！我可以帮你查询已报名班次的**考勤、视频、作业和考试**进度。\n\n请告诉我课程名或班次名，例如「Python 全栈第 5 期」。"}},
    {"id": 3, "message_id": "m3", "role": "USER", "created_at": iso(4),
     "conversation_id": "con_demo_1", "content": {"text": "Python 全栈第 5 期"}},
    {"id": 4, "message_id": "m4", "role": "AI", "created_at": iso(2),
     "conversation_id": "con_demo_1",
     "content": {"text": "**Python 全栈第 5 期** 的学习情况：\n\n- 出勤：11 / 12 次\n- 视频：38 / 42 个\n- 作业：9 / 10 次（1 次逾期未交）\n- 考试：2 / 3 场，平均 86 分\n\n需要我展开某一项吗？",
                 "choices": [{"object_type": "cohort", "object_id": "501", "label": "查看考试成绩"},
                             {"object_type": "cohort", "object_id": "501", "label": "查看作业情况"}]}},
]

HANDOFFS = [
    {"id": "handoff_1", "user_id": "386", "summary": "学员反馈第三章视频一直加载不出来，情绪较急，要求尽快处理。",
     "status": "WAITING", "staff_id": None, "conversation_id": "con_demo_1",
     "created_at": iso(6), "is_mine": False},
    {"id": "handoff_2", "user_id": "573", "summary": "咨询退款到账时间，已解释 1-3 个工作日。",
     "status": "ACTIVE", "staff_id": "edu-staff-01", "conversation_id": "con_demo_2",
     "created_at": iso(40), "is_mine": True},
    {"id": "handoff_3", "user_id": "366", "summary": "投诉课程内容与宣传不符，要求退课。",
     "status": "RESOLVE", "staff_id": "edu-staff-01", "conversation_id": "con_demo_3",
     "created_at": iso(300), "is_mine": True},
]

HANDOFF_MESSAGES = {
    "handoff_1": [
        {"role": "USER", "content": {"text": "第三章的视频一直加载不出来，我要投诉"}, "created_at": iso(8)},
        {"role": "AI", "content": {"text": "很抱歉影响你的学习。已为你转接人工客服优先处理，请稍候。"}, "created_at": iso(7)},
    ],
    "handoff_2": [
        {"role": "USER", "content": {"text": "退款什么时候到账"}, "created_at": iso(42)},
        {"role": "HUMAN", "content": {"text": "你好，退款审批通过后 1-3 个工作日原路退回，我这边帮你查一下进度。"}, "created_at": iso(41)},
        {"role": "USER", "content": {"text": "好的谢谢"}, "created_at": iso(39)},
    ],
}

PRODUCTS = [
    {"seriesId": 11, "seriesName": "Python 全栈工程师训练营", "coverUrl": None,
     "deliveryModeCode": "online_live", "saleStatusCode": "on_sale", "avgScore": 4.8, "reviewCount": 126},
    {"seriesId": 12, "seriesName": "数据分析与可视化进阶", "coverUrl": None,
     "deliveryModeCode": "online_recorded", "saleStatusCode": "on_sale", "avgScore": 4.6, "reviewCount": 88},
    {"seriesId": 13, "seriesName": "前端工程化实战", "coverUrl": None,
     "deliveryModeCode": "online_live", "saleStatusCode": "on_sale", "avgScore": 4.7, "reviewCount": 64},
    {"seriesId": 14, "seriesName": "少儿编程启蒙（线下）", "coverUrl": None,
     "deliveryModeCode": "offline_face_to_face", "saleStatusCode": "on_sale", "avgScore": 4.9, "reviewCount": 41},
    {"seriesId": 15, "seriesName": "考研数学全程班", "coverUrl": None,
     "deliveryModeCode": "hybrid", "saleStatusCode": "on_sale", "avgScore": 4.5, "reviewCount": 203},
    {"seriesId": 16, "seriesName": "Java 后端架构师之路", "coverUrl": None,
     "deliveryModeCode": "online_recorded", "saleStatusCode": "on_sale", "avgScore": 4.4, "reviewCount": 57},
]

SERIES_DETAIL = {
    "seriesId": 11,
    "seriesName": "Python 全栈工程师训练营",
    "description": "从语法基础到 Django / FastAPI 后端、Vue 前端与部署运维的完整路径，配套 6 个企业级项目。适合零基础转行与在职提升。",
    "deliveryModeCode": "online_live",
    "targetLearnerIdentityCodes": ["student", "worker"],
    "targetLearningGoalCodes": ["job_hunting", "skill_improvement"],
    "targetGradeCodes": [],
    "saleStatusCode": "on_sale",
    "avgScore": 4.8,
    "reviewCount": 126,
    "cohorts": [
        {"cohortId": 501, "cohortName": "Python 全栈第 5 期", "salePrice": 6980.0,
         "campusName": None, "headTeacherName": "李明", "startDate": "2026-03-02", "endDate": "2026-09-02"},
        {"cohortId": 502, "cohortName": "Python 全栈第 6 期（周末班）", "salePrice": 7280.0,
         "campusName": None, "headTeacherName": "王芳", "startDate": "2026-04-11", "endDate": "2026-10-11"},
    ],
}

COHORTS = [
    {"cohortId": 501, "cohortName": "Python 全栈第 5 期", "seriesName": "Python 全栈工程师训练营",
     "enrollStatusCode": "active", "enrollAt": iso(12000)},
    {"cohortId": 502, "cohortName": "数据分析第 3 期", "seriesName": "数据分析与可视化进阶",
     "enrollStatusCode": "completed", "enrollAt": iso(40000)},
]

PROGRESS = {
    "cohortId": 501, "cohortName": "Python 全栈第 5 期", "seriesName": "Python 全栈工程师训练营",
    "enrollStatusCode": "active",
    "attendance": {"totalSessions": 12, "presentCount": 11, "absentCount": 1},
    "video": {"totalVideos": 42, "completedVideos": 38, "watchedSeconds": 20140},
    "homework": {"totalHomeworks": 10, "submittedCount": 9, "correctedCount": 7, "expiredUnsubmittedCount": 1},
    "exam": {"totalExams": 3, "submittedCount": 2, "absentCount": 0,
             "scores": [{"examName": "阶段测验一", "score": 92.0, "totalScore": 100.0},
                        {"examName": "阶段测验二", "score": 80.0, "totalScore": 100.0}]},
}

ORDERS = [
    {"orderId": 116, "orderNo": "ORD0000000116", "orderStatusCode": "paid",
     "payableAmount": 6980.0, "paidAmount": 6980.0, "createdAt": iso(12000)},
    {"orderId": 117, "orderNo": "ORD0000000117", "orderStatusCode": "pending",
     "payableAmount": 7280.0, "paidAmount": None, "createdAt": iso(300)},
    {"orderId": 118, "orderNo": "ORD0000000118", "orderStatusCode": "refunded",
     "payableAmount": 3980.0, "paidAmount": 3980.0, "createdAt": iso(40000)},
]

ORDER_DETAIL = {
    "orderId": 116, "orderNo": "ORD0000000116", "orderStatusCode": "paid",
    "totalAmount": 6980.0, "discountAmount": 300.0, "payableAmount": 6680.0, "paidAmount": 6680.0,
    "paymentSummary": {"paymentStatusCode": "paid", "paidAt": iso(11990)},
    "items": [
        {"orderItemId": 301, "cohortId": 501, "itemName": "Python 全栈第 5 期",
         "orderItemStatusCode": "paid", "unitPrice": 6980.0, "payableAmount": 6680.0,
         "servicePeriodDays": 180, "refundableAmount": 6680.0},
    ],
    "refundSummary": {"refundRequestCount": 0, "refundAmount": 0},
}

REFUNDS = [
    {"refundRequestId": 21, "refundNo": "RF202601120930120001", "refundStatusCode": "approved",
     "applyAmount": 3980.0, "approvedAmount": 3980.0, "appliedAt": iso(40000),
     "approvedAt": iso(39000), "refundedAt": None},
    {"refundRequestId": 22, "refundNo": "RF202602281410080002", "refundStatusCode": "pending",
     "applyAmount": 1200.0, "approvedAmount": None, "appliedAt": iso(600),
     "approvedAt": None, "refundedAt": None},
]

TICKETS = [
    {"ticketId": 31, "ticketNo": "TK20260228091500001", "ticketType": "complaint",
     "ticketStatus": "in_progress", "title": "第三章视频一直加载不出来",
     "openedAt": iso(600)},
    {"ticketId": 32, "ticketNo": "TK20260112102000002", "ticketType": "refund",
     "ticketStatus": "closed", "title": "退课退款进度咨询", "openedAt": iso(40000)},
]

RUNS = [
    {"id": "trace_7e9ed7a654674478a37cf35a602516d8", "conversation_id": "con_demo_1",
     "state": "ANSWER", "model_name": "deepseek-chat", "latency_ms": 3214,
     "input_tokens": 2860, "output_tokens": 214, "created_at": iso(2)},
    {"id": "trace_1a2b3c4d5e6f708192a3b4c5d6e7f809", "conversation_id": "con_demo_2",
     "state": "CLARIFY", "model_name": "deepseek-chat", "latency_ms": 1890,
     "input_tokens": 1420, "output_tokens": 96, "created_at": iso(9)},
    {"id": "trace_99887766554433221100ffeeddccbbaa", "conversation_id": "con_demo_3",
     "state": "REQUEST_HANDOFF", "model_name": "qwen-plus", "latency_ms": 5402,
     "input_tokens": 3110, "output_tokens": 152, "created_at": iso(31)},
    {"id": "trace_0f1e2d3c4b5a69788796a5b4c3d2e1f0", "conversation_id": "con_demo_1",
     "state": "FAILED", "model_name": "deepseek-chat", "latency_ms": 15020,
     "input_tokens": 980, "output_tokens": 0, "created_at": iso(64)},
]

TRACE_DETAIL = {
    "run": {"id": "trace_7e9ed7a654674478a37cf35a602516d8", "state": "ANSWER",
            "prompt_version": "customer-support-v1", "latency_ms": 3214,
            "input_tokens": 2860, "output_tokens": 214,
            "outcome": {"reply_type": "ANSWER",
                        "text": "**Python 全栈第 5 期** 的学习情况：出勤 11/12，视频 38/42……"}},
    "tool_calls": [
        {"tool_call_id": "call_1", "tool_name": "load_skill", "arguments": {"skill_code": "learning_service"},
         "latency_ms": 12, "success": True},
        {"tool_call_id": "call_2", "tool_name": "get_cohort_progress",
         "arguments": {"query": "Python 全栈 第5期", "page": 1}, "latency_ms": 143, "success": True},
    ],
}

KNOWLEDGE = [
    {"file_name": "教育客服演示规则.pdf", "chunks": 7, "created_at": iso(20000),
     "preview": "退款政策：学员在开课后 7 个自然日内可申请无理由退款，已消耗课时按实际单价扣除……"},
]

METRICS_CHAT = {"conversations": 128, "handoffs": 34, "queued": 2, "human": 1, "resolved": 31,
                "csat": {"count": 26, "average": 4.42,
                         "distribution": {"5": 15, "4": 7, "3": 3, "2": 1, "1": 0}}}

METRICS_AGENT = {"agent_runs": 412, "average_latency_ms": 2860.4,
                 "input_tokens": 1_204_880, "output_tokens": 92_140}


ROLE = "customer"


def ok(data):
    return {"success": True, "code": "OK", "message": "ok", "data": data}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length) if length else None
        if path == "/api/v1/chat/messages":
            return self._send(None, 204)
        if re.fullmatch(r"/api/v1/chat/conversations", path):
            return self._send({"conversation_id": "con_demo_1"})
        if re.fullmatch(r"/api/v1/chat/conversations/[^/]+/resume", path):
            return self._send({"conversation_id": "con_demo_1"})
        if re.fullmatch(r"/api/v1/chat/conversations/[^/]+/rating", path):
            return self._send({"score": 5, "comment": "不错"})
        if re.fullmatch(r"/api/v1/handoffs/[^/]+/(accept|resolve)", path):
            return self._send({})
        if re.fullmatch(r"/api/v1/handoffs/[^/]+/messages", path):
            return self._send({})
        return self._send({"detail": "not found"}, 404)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path == "/api/v1/chat/history":
            viewing = (query.get("conversation_id") or ["con_demo_1"])[0]
            return self._send({
                "conversation_id": "con_demo_1",
                "viewing_conversation_id": viewing,
                "conversation_mode": "AI",
                "conversations": CONVERSATIONS,
                "messages": MESSAGES if viewing == "con_demo_1" else [],
                "has_more": False,
                "active_task": None,
                "suspended_tasks": [],
                "queue": None,
                "rating": None,
            })
        if path == "/api/v1/chat/queue":
            return self._send({})
        if path == "/api/v1/handoffs":
            return self._send(HANDOFFS)
        match = re.fullmatch(r"/api/v1/handoffs/([^/]+)/messages", path)
        if match:
            return self._send({"messages": HANDOFF_MESSAGES.get(match.group(1), [])})
        if path == "/api/v1/admin/metrics":
            return self._send(METRICS_CHAT if ROLE == "customer" else METRICS_AGENT)
        if path == "/api/v1/runs":
            return self._send(RUNS)
        if re.fullmatch(r"/api/v1/runs/[^/]+", path):
            return self._send(TRACE_DETAIL)
        if path == "/api/v1/knowledge":
            return self._send(KNOWLEDGE)
        if path == "/api/v1/products":
            keyword = (query.get("query") or [""])[0]
            rows = [row for row in PRODUCTS if keyword in row["seriesName"]] if keyword else PRODUCTS
            return self._send(ok({"list": rows, "pageNo": 1, "pageSize": 20, "total": len(rows)}))
        if re.fullmatch(r"/api/v1/products/\d+", path):
            return self._send(ok(SERIES_DETAIL))
        if path == "/api/v1/learning/progress":
            if query.get("cohort_id"):
                return self._send(ok(PROGRESS))
            return self._send(ok({"list": COHORTS, "pageNo": 1, "pageSize": 20, "total": len(COHORTS)}))
        if path == "/api/v1/orders":
            return self._send(ok({"list": ORDERS, "pageNo": 1, "pageSize": 20, "total": len(ORDERS)}))
        if re.fullmatch(r"/api/v1/orders/[^/]+", path):
            return self._send(ok(ORDER_DETAIL))
        if path == "/api/v1/after-sales":
            rows = REFUNDS if (query.get("kind") or ["refund"])[0] == "refund" else TICKETS
            return self._send(ok({"list": rows, "pageNo": 1, "pageSize": 20, "total": len(rows)}))
        return self._send({"detail": "not found"}, 404)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8099)
    parser.add_argument("--role", choices=["customer", "education", "agent"], default="customer",
                        help="模拟哪个服务的路由表")
    args = parser.parse_args()
    ROLE = args.role
    print(f"mock api ({ROLE}) on http://127.0.0.1:{args.port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
