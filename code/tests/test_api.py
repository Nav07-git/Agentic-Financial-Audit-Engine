"""Unit and integration tests for the FastAPI financial advisor endpoints."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import sys
import unittest

# Ensure code root is in sys.path
CODE_ROOT = Path(__file__).resolve().parent.parent
if str(CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(CODE_ROOT))

from fastapi.testclient import TestClient
from api.app import app


class TestAdvisorAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_health_endpoint(self):
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "ok")
        self.assertIn("modes", data)
        self.assertIn("llm_ollama", data["modes"])
        self.assertEqual(data["llm_provider"], "ollama")

    def test_demo_profiles_endpoint(self):
        resp = self.client.get("/api/demo-profiles")
        self.assertEqual(resp.status_code, 200)
        profiles = resp.json()
        self.assertGreaterEqual(len(profiles), 4)
        ids = [p["id"] for p in profiles]
        self.assertIn("affordable_now_laptop", ids)
        self.assertIn("installments_camera", ids)
        self.assertIn("not_affordable_luxury", ids)

    def test_analyze_affordable_now(self):
        payload = {
            "request_id": "test_req_01",
            "user_id": "demo_maya",
            "request_date": date.today().isoformat(),
            "request_type": "purchase",
            "requested_amount": 1000.0,
            "desired_completion_date": (date.today() + timedelta(days=30)).isoformat(),
            "allows_partial_payment": True,
            "request_text": "Can I buy a laptop?",
            "profile": {
                "user_id": "demo_maya",
                "home_currency": "USD",
                "current_available_balance": 8000.0,
                "minimum_balance_to_keep": 2000.0,
                "financial_priorities": ["emergency_savings"],
                "expense_categories_to_protect": ["rent"],
                "expense_categories_user_is_willing_to_reduce": [],
                "expense_categories_user_is_willing_to_stop": [],
                "payment_methods_user_will_consider": ["full_payment"],
                "max_installment_months": 6,
            },
        }
        resp = self.client.post("/api/analyze", json=payload)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["affordability_status"], "affordable_now")
        self.assertEqual(data["recommended_payment_method"], "full_payment")
        self.assertEqual(data["amount_safe_to_pay"], 1000.0)
        self.assertGreater(len(data["balance_points"]), 0)

    def test_analyze_not_affordable(self):
        payload = {
            "request_id": "test_req_02",
            "user_id": "demo_liam",
            "request_date": date.today().isoformat(),
            "request_type": "travel",
            "requested_amount": 20000.0,
            "desired_completion_date": (date.today() + timedelta(days=15)).isoformat(),
            "allows_partial_payment": False,
            "request_text": "Can I book a 20k luxury tour?",
            "profile": {
                "user_id": "demo_liam",
                "home_currency": "USD",
                "current_available_balance": 2500.0,
                "minimum_balance_to_keep": 2000.0,
                "financial_priorities": ["travel"],
                "expense_categories_to_protect": ["rent"],
                "expense_categories_user_is_willing_to_reduce": [],
                "expense_categories_user_is_willing_to_stop": [],
                "payment_methods_user_will_consider": ["full_payment"],
                "max_installment_months": None,
            },
        }
        resp = self.client.post("/api/analyze", json=payload)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["affordability_status"], "not_affordable")
        self.assertEqual(data["recommended_payment_method"], "not_recommended")

    def test_forecast_endpoint(self):
        resp = self.client.get("/api/forecast?user_id=demo_maya")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["user_id"], "demo_maya")
        self.assertEqual(len(data["points"]), 91)  # 90 days inclusive

    def test_upcoming_transactions_endpoint(self):
        resp = self.client.get("/api/transactions/upcoming?user_id=demo_maya")
        self.assertEqual(resp.status_code, 200)
        txs = resp.json()
        self.assertIsInstance(txs, list)

    def test_receipt_upload_invalid_type(self):
        # Text file should be rejected with 415
        files = {"file": ("notes.txt", b"some text", "text/plain")}
        resp = self.client.post("/api/receipts/upload", files=files)
        self.assertEqual(resp.status_code, 415)

    def test_receipt_upload_valid_image(self):
        # 1x1 transparent PNG bytes
        png_bytes = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01"
            b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        files = {"file": ("receipt.png", png_bytes, "image/png")}
        resp = self.client.post("/api/receipts/upload", files=files)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["requires_user_confirmation"])
        self.assertEqual(data["filename"], "receipt.png")


if __name__ == "__main__":
    unittest.main()
