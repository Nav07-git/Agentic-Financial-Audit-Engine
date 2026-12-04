"""Focused regression and validation tests for Buy or Wait? financial engine."""
from __future__ import annotations

import csv
from datetime import date
from decimal import Decimal
from pathlib import Path
import sys
import unittest

# Ensure code directory is in sys.path for robust imports
CODE_DIR = Path(__file__).resolve().parent.parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from data.loader import load_exchange_rates, load_requests
from data.models import ExchangeRate, FinancialEvent, FinancialProfile, Request
from finance.affordability import calculate_amount_safe_to_pay, calculate_earliest_date_for_full_payment
from finance.cashflow import (
    BalancePoint,
    ForecastResult,
    cashflow_treatment,
    to_cashflow_event,
)
from finance.evidence import (
    OUTPUT_COLUMNS,
    STATUSES,
    METHODS,
    convert_amount,
    validate_final_decision,
    FinalDecision,
)
from finance.planning import Payment, serialize_payment_plan


class TestOutputContract(unittest.TestCase):
    """Test output.csv schema, row counts, and enum constraints."""

    @classmethod
    def setUpClass(cls):
        cls.project_root = Path(__file__).resolve().parent.parent.parent
        cls.output_path = cls.project_root / "output.csv"
        cls.requests_path = cls.project_root / "dataset" / "requests.csv"

    def test_output_file_exists_and_row_count(self):
        self.assertTrue(self.output_path.is_file(), "output.csv must exist at repository root")
        with self.output_path.open("r", encoding="utf-8") as f:
            reader = list(csv.DictReader(f))
        self.assertEqual(len(reader), 250, "output.csv must contain exactly 250 evaluation rows")

    def test_output_schema_and_column_order(self):
        with self.output_path.open("r", encoding="utf-8") as f:
            reader = csv.reader(f)
            header = next(reader)
        self.assertEqual(tuple(header), OUTPUT_COLUMNS, "output.csv header must match exact contract order")

    def test_output_request_ids_match_order(self):
        expected_requests = load_requests(self.project_root / "dataset")
        with self.output_path.open("r", encoding="utf-8") as f:
            reader = list(csv.DictReader(f))
        self.assertEqual(len(reader), len(expected_requests))
        for expected, actual in zip(expected_requests, reader):
            self.assertEqual(expected.request_id, actual["request_id"])
            safe_amt = Decimal(actual["amount_safe_to_pay"])
            self.assertGreaterEqual(safe_amt, Decimal("0"))
            self.assertLessEqual(safe_amt, expected.requested_amount)
            self.assertIn(actual["affordability_status"], STATUSES)
            self.assertIn(actual["recommended_payment_method"], METHODS)


class TestFinancialDomainCorrectness(unittest.TestCase):
    """Test cashflow treatment, currency conversion, and capacity calculations."""

    def test_cashflow_treatment_rules(self):
        # Pending debits must be reserved
        pending_debit = FinancialEvent(
            event_id="e1", user_id="u1", event_type="expense", description="bill",
            category="utilities", direction="debit", amount=Decimal("100"),
            currency="USD", event_date=date(2026, 1, 1), settlement_date=None,
            status="pending", linked_event_id=None, flexibility=None, minimum_allowed_amount=None,
        )
        cf_event = to_cashflow_event(pending_debit)
        self.assertIsNotNone(cf_event)
        self.assertEqual(cashflow_treatment(cf_event), "pending_reserved_outflow")

        # Pending credits must be ignored
        pending_credit = FinancialEvent(
            event_id="e2", user_id="u1", event_type="income", description="bonus",
            category="salary", direction="credit", amount=Decimal("500"),
            currency="USD", event_date=date(2026, 1, 1), settlement_date=None,
            status="pending", linked_event_id=None, flexibility=None, minimum_allowed_amount=None,
        )
        cf_credit = to_cashflow_event(pending_credit)
        self.assertEqual(cashflow_treatment(cf_credit), "ignored")

        # Non-cash events must be excluded
        non_cash = FinancialEvent(
            event_id="e3", user_id="u1", event_type="adjustment", description="points",
            category="rewards", direction="non_cash", amount=Decimal("50"),
            currency="USD", event_date=date(2026, 1, 1), settlement_date=None,
            status="settled", linked_event_id=None, flexibility=None, minimum_allowed_amount=None,
        )
        self.assertIsNone(to_cashflow_event(non_cash))

    def test_currency_conversion(self):
        rates = [
            ExchangeRate(rate_date=date(2026, 5, 1), from_currency="USD", to_currency="EUR", rate=Decimal("0.92")),
        ]
        # Same currency
        amt = convert_amount(
            amount=Decimal("100"), from_currency="USD", to_currency="USD",
            settlement_date=date(2026, 5, 1), exchange_rates=rates,
        )
        self.assertEqual(amt, Decimal("100"))

        # Converted currency
        converted = convert_amount(
            amount=Decimal("100"), from_currency="USD", to_currency="EUR",
            settlement_date=date(2026, 5, 1), exchange_rates=rates,
        )
        self.assertEqual(converted, Decimal("92.00"))

        # Missing date rate returns None without inventing numbers
        missing = convert_amount(
            amount=Decimal("100"), from_currency="USD", to_currency="EUR",
            settlement_date=date(2026, 5, 2), exchange_rates=rates,
        )
        self.assertIsNone(missing)

    def test_amount_safe_to_pay_calculation(self):
        # Forecast with starting 1000, min required 500, min projected 800
        forecast = ForecastResult(
            request_date=date(2026, 1, 1),
            forecast_end_date=date(2026, 4, 1),
            starting_balance=Decimal("1000"),
            minimum_balance_required=Decimal("500"),
            minimum_projected_balance=Decimal("800"),
            minimum_balance_date=date(2026, 2, 1),
            is_safe=True,
            balance_points=(),
        )
        # Capacity is 800 - 500 = 300
        safe = calculate_amount_safe_to_pay(requested_amount=Decimal("500"), forecast=forecast)
        self.assertEqual(safe, Decimal("300"))

        # When requested amount is smaller than capacity
        safe_small = calculate_amount_safe_to_pay(requested_amount=Decimal("200"), forecast=forecast)
        self.assertEqual(safe_small, Decimal("200"))


class TestDecisionValidation(unittest.TestCase):
    """Test schema and semantics validation in finalize_decision."""

    def test_valid_full_payment(self):
        req = Request(
            request_id="r1", user_id="u1", request_date=date(2026, 1, 1),
            request_type="purchase", requested_amount=Decimal("100"),
            desired_completion_date=date(2026, 2, 1), allows_partial_payment=True,
            request_text="Can I buy?",
        )
        decision = FinalDecision(
            request_id="r1",
            amount_safe_to_pay=Decimal("100"),
            affordability_status="affordable_now",
            recommended_payment_method="full_payment",
            payment_plan="2026-01-01:100",
            earliest_date_for_full_payment=date(2026, 1, 1),
            spending_changes_needed="none",
            decision_explanation="Full payment is safe today.",
        )
        # Should not raise
        validate_final_decision(decision, req)

    def test_invalid_partial_payment_mismatched_sum(self):
        req = Request(
            request_id="r2", user_id="u1", request_date=date(2026, 1, 1),
            request_type="purchase", requested_amount=Decimal("100"),
            desired_completion_date=date(2026, 2, 1), allows_partial_payment=True,
            request_text="Can I buy?",
        )
        # Two payments sum to 90 instead of 100
        decision = FinalDecision(
            request_id="r2",
            amount_safe_to_pay=Decimal("40"),
            affordability_status="affordable_with_plan",
            recommended_payment_method="partial_payment",
            payment_plan="2026-01-01:40|2026-01-15:50",
            earliest_date_for_full_payment=date(2026, 1, 15),
            spending_changes_needed="none",
            decision_explanation="Partial payment plan.",
        )
        with self.assertRaises(ValueError):
            validate_final_decision(decision, req)


if __name__ == "__main__":
    unittest.main()
