"""Unit tests for the Ollama LLM calling tool and non-deterministic decision agent."""
from __future__ import annotations

import io
import json
import os
import sys
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

CODE_DIR = Path(__file__).resolve().parent.parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from agent_tools import invoke_llm_tool
from ai.decision_agent import decide_with_llm
from ai.llm_client import LLMResponse, call_ollama_chat, get_llm_config
from data.models import FinancialProfile, Request
from finance.cashflow import BalancePoint, ForecastResult
from tracker import UsageTracker


class _FakeHTTPResponse:
    def __init__(self, payload: dict, status: int = 200) -> None:
        self._data = json.dumps(payload).encode("utf-8")
        self.status = status

    def read(self) -> bytes:
        return self._data

    def __enter__(self) -> "_FakeHTTPResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


class TestOllamaLLMTool(unittest.TestCase):
    def setUp(self) -> None:
        UsageTracker._instance = None

    def test_default_temperature_is_non_deterministic(self) -> None:
        cfg = get_llm_config()
        self.assertGreater(cfg["temperature"], 0.0)
        self.assertEqual(cfg["provider"], "ollama")

    def test_call_ollama_chat_payload_and_usage_tracking(self) -> None:
        captured: dict = {}

        def fake_urlopen(req, timeout=60.0):
            captured["url"] = req.full_url
            captured["body"] = json.loads(req.data.decode("utf-8"))
            return _FakeHTTPResponse(
                {
                    "message": {"content": '{"ok": true}'},
                    "prompt_eval_count": 42,
                    "eval_count": 18,
                }
            )

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            resp = call_ollama_chat(
                prompt="Test prompt",
                system_prompt="Test system",
                model="llama3.2",
                temperature=0.4,
                json_mode=True,
            )

        self.assertEqual(captured["url"], "http://localhost:11434/api/chat")
        self.assertEqual(captured["body"]["model"], "llama3.2")
        self.assertEqual(captured["body"]["format"], "json")
        self.assertEqual(captured["body"]["options"]["temperature"], 0.4)
        self.assertEqual(resp.content, '{"ok": true}')
        self.assertEqual(resp.provider, "ollama")

        tracker = UsageTracker.get_instance()
        self.assertEqual(tracker.calls, 1)
        self.assertEqual(tracker.input_tokens, 42)
        self.assertEqual(tracker.output_tokens, 18)
        self.assertEqual(tracker.estimated_cost, 0.0)

    def test_invoke_llm_tool_routes_to_ollama(self) -> None:
        with patch(
            "ai.llm_client.call_ollama_chat",
            return_value=LLMResponse(content="hello from ollama", provider="ollama", model="llama3.2"),
        ) as mock_call:
            out = invoke_llm_tool("Say hi", temperature=0.5)
        self.assertEqual(out, "hello from ollama")
        mock_call.assert_called_once()


class TestLLMDecisionAgent(unittest.TestCase):
    def _sample_inputs(self):
        today = date(2026, 5, 1)
        req = Request(
            request_id="req_llm_1",
            user_id="user_1",
            request_date=today,
            request_type="purchase",
            requested_amount=Decimal("500"),
            desired_completion_date=today + timedelta(days=30),
            allows_partial_payment=True,
            request_text="Buy a monitor",
        )
        profile = FinancialProfile(
            user_id="user_1",
            home_currency="USD",
            current_available_balance=Decimal("3000"),
            minimum_balance_to_keep=Decimal("1000"),
            financial_priorities=("emergency_savings",),
            expense_categories_to_protect=("rent",),
            expense_categories_user_is_willing_to_reduce=(),
            expense_categories_user_is_willing_to_stop=(),
            payment_methods_user_will_consider=("full_payment", "partial_payment"),
            max_installment_months=6,
        )
        points = tuple(
            BalancePoint(
                event_date=today + timedelta(days=i),
                starting_balance=Decimal("3000"),
                inflows=Decimal("0"),
                outflows=Decimal("0"),
                ending_balance=Decimal("3000"),
            )
            for i in range(91)
        )
        forecast = ForecastResult(
            request_date=today,
            forecast_end_date=today + timedelta(days=90),
            starting_balance=Decimal("3000"),
            minimum_balance_required=Decimal("1000"),
            minimum_projected_balance=Decimal("3000"),
            minimum_balance_date=today,
            is_safe=True,
            balance_points=points,
        )
        return req, profile, forecast

    def test_decide_with_llm_uses_llm_response(self) -> None:
        req, profile, forecast = self._sample_inputs()
        llm_json = json.dumps(
            {
                "affordability_status": "affordable_now",
                "recommended_payment_method": "full_payment",
                "payment_plan": "2026-05-01:500",
                "spending_changes_needed": "none",
                "decision_explanation": "LLM verified $3000 balance easily covers $500 while keeping $1000 reserve.",
            }
        )
        with patch(
            "ai.decision_agent.call_llm",
            return_value=LLMResponse(content=llm_json, provider="ollama", model="llama3.2"),
        ):
            final, source = decide_with_llm(
                request=req,
                profile=profile,
                forecast=forecast,
                amount_safe_to_pay=Decimal("500"),
                earliest_date_for_full_payment=req.request_date,
            )

        self.assertEqual(source, "llm:ollama:llama3.2")
        self.assertEqual(final.affordability_status, "affordable_now")
        self.assertEqual(final.recommended_payment_method, "full_payment")
        self.assertIn("LLM verified", final.decision_explanation)

    def test_decide_with_llm_retries_on_validation_error(self) -> None:
        req, profile, forecast = self._sample_inputs()
        bad_json = json.dumps(
            {
                "affordability_status": "affordable_now",
                "recommended_payment_method": "full_payment",
                "payment_plan": "none",  # invalid for full_payment
                "spending_changes_needed": "none",
                "decision_explanation": "Oops",
            }
        )
        good_json = json.dumps(
            {
                "affordability_status": "affordable_now",
                "recommended_payment_method": "full_payment",
                "payment_plan": "2026-05-01:500",
                "spending_changes_needed": "none",
                "decision_explanation": "Fixed plan on retry.",
            }
        )
        with patch(
            "ai.decision_agent.call_llm",
            side_effect=[
                LLMResponse(content=bad_json, provider="ollama", model="llama3.2"),
                LLMResponse(content=good_json, provider="ollama", model="llama3.2"),
            ],
        ) as mock_call:
            final, source = decide_with_llm(
                request=req,
                profile=profile,
                forecast=forecast,
                amount_safe_to_pay=Decimal("500"),
                earliest_date_for_full_payment=req.request_date,
                max_retries=1,
            )
        self.assertEqual(mock_call.call_count, 2)
        self.assertEqual(source, "llm:ollama:llama3.2")
        self.assertEqual(final.payment_plan, "2026-05-01:500")

    def test_require_llm_raises_when_unavailable(self) -> None:
        req, profile, forecast = self._sample_inputs()
        with patch.dict(os.environ, {"REQUIRE_LLM": "true"}):
            with patch("ai.decision_agent.call_llm", side_effect=ConnectionRefusedError("offline")):
                with self.assertRaises(RuntimeError):
                    decide_with_llm(
                        request=req,
                        profile=profile,
                        forecast=forecast,
                        amount_safe_to_pay=Decimal("500"),
                        earliest_date_for_full_payment=req.request_date,
                        max_retries=0,
                    )


if __name__ == "__main__":
    unittest.main()
