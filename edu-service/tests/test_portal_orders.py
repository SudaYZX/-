from uuid import uuid4

from fastapi.testclient import TestClient

from src.app.app import app
from src.app.data_api import app as data_app


def test_order_access_and_refund_receipt(samples, user_headers):
    from test_orders_and_payments import create_order, create_payment, notify_payment_paid
    from src.infrastructure.db import fetch_one

    learner = samples.user_with_student
    uid = learner["user_id"]
    headers = {**user_headers(uid), "X-User-Id": str(uid + 1)}
    with TestClient(data_app) as data:
        cohort = samples.on_sale_series_with_cohort["cohort_id"]
        order_id = create_order(data, user_headers, uid, learner["student_id"], cohort)
        payment_id = create_payment(data, user_headers, uid, order_id)
        payment = fetch_one("SELECT payment_no, order_id, payment_channel, amount FROM payment_record WHERE id=%s", (payment_id,))
        notify_payment_paid(data, payment)
    number = fetch_one("SELECT order_no FROM `order` WHERE id=%s", (order_id,))["order_no"]
    with TestClient(app) as client:
        path = f"/api/v1/orders/{number}"
        assert client.get(path, headers={"X-User-Id": str(uid)}).status_code == 401
        detail = client.get(path, headers=headers).json()
        assert detail["success"] and detail["data"]["orderNo"] == number
        assert not client.get(path, headers=user_headers(uid + 1)).json()["success"]
        item = detail["data"]["items"][0]["orderItemId"]
        confirm = f"/api/v1/support-tasks/{uuid4()}/confirm"
        body = {"kind":"refund", "orderNo":number, "itemId":item, "description":"接口合并回归",
                "category":"personal_reason", "amount":"0.01"}
        first = client.post(confirm, headers=headers, json=body)
        assert first.status_code == 200 and first.json()["refundNo"]
        assert client.post(confirm, headers=headers, json=body).json() == first.json()

