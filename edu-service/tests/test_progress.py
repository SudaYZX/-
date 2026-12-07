import os
import unittest
from unittest.mock import patch

import jwt
from fastapi.testclient import TestClient
from src.app.app import app
from src.app.routers import enrollments


class ProgressTests(unittest.TestCase):
    def setUp(self):
        secret = "local-test-key-for-signature-check-only"
        env = patch.dict(os.environ, {"JWT_SECRET": secret, "JWT_ALGORITHM": "HS256"})
        env.start()
        self.addCleanup(env.stop)
        token = jwt.encode({"user_id": "386", "role": "user"}, secret, algorithm="HS256")
        self.headers = {"Authorization": f"Bearer {token}", "X-User-Id": "573"}

    def run_query(self, rows, **query_params):
        self.calls = []

        def cohorts(user, *, keyword, page_no, page_size):
            self.assertEqual((user, keyword, page_no, page_size), (386, query_params.get("query", ""), 1, 10))
            self.calls.append("/me/cohorts")
            return {"data": {"list": rows, "total": len(rows)}, "message": "ok"}

        def progress(cohort_id, user):
            self.assertEqual(user, 386)
            self.calls.append(f"/me/cohorts/{cohort_id}/progress")
            return {"data": {"attendance": {"presentCount": 1}}, "message": "ok"}

        with (TestClient(app) as client,
              patch("src.app.dependencies.fetch_one", return_value={"id": 386}),
              patch.object(enrollments, "list_my_cohorts", side_effect=cohorts),
              patch.object(enrollments, "get_my_cohort_progress", side_effect=progress)):
            result = client.get("/api/v1/learning/progress", headers=self.headers, params=query_params)
        self.assertEqual(result.status_code, 200)
        return result.json()["data"]

    def test_one_match_reads_progress(self):
        data = self.run_query([{"cohortId": 17, "cohortName": "秋季班"}], query="秋季")
        self.assertEqual(data["cohortId"], 17)
        self.assertEqual(self.calls, ["/me/cohorts", "/me/cohorts/17/progress"])

    def test_multiple_matches_only_offers_owned_cohorts(self):
        data = self.run_query([{"cohortId": 20}, {"cohortId": 21}], query="Python")
        self.assertEqual(data["total"], 2)
        self.assertEqual(self.calls, ["/me/cohorts"])

    def test_no_match(self):
        data = self.run_query([], query="从未报名")
        self.assertEqual(data["list"], [])
        self.assertEqual(self.calls, ["/me/cohorts"])

    def test_selected_cohort_uses_ownership_checked_endpoint(self):
        self.run_query([], cohort_id=20)
        self.assertEqual(self.calls, ["/me/cohorts/20/progress"])
