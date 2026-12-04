"""Pydantic schemas for the Buy or Wait? Financial Advisor API."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = "ok"
    engine: str = "Buy or Wait? LLM-Powered Financial Engine"
    version: str = "1.0.0"
    modes: list[str] = ["llm_ollama", "llm_openai", "llm_multimodal"]
    has_llm_key: bool = False
    ollama_available: bool = False
    llm_provider: str = "ollama"
    llm_model: str = "llama3.2"


class PaymentOptionInput(BaseModel):
    payment_option_id: str
    request_id: str
    payment_method: str = "installments"
    payment_amount: Decimal
    number_of_payments: int
    first_payment_date: date
    payment_frequency_days: int | None = 30
    financing_fee: Decimal = Decimal("0")
    total_payable_amount: Decimal


class FinancialEventInput(BaseModel):
    event_id: str
    user_id: str
    event_type: str = "expense"
    description: str
    category: str
    direction: str = "debit"  # debit or credit
    amount: Decimal | None = None
    currency: str = "USD"
    event_date: date
    settlement_date: date | None = None
    status: str = "settled"  # settled, pending, scheduled
    linked_event_id: str | None = None
    flexibility: str | None = None  # stoppable, reducible, fixed
    minimum_allowed_amount: Decimal | None = None


class FinancialProfileInput(BaseModel):
    user_id: str
    home_currency: str = "USD"
    current_available_balance: Decimal
    minimum_balance_to_keep: Decimal
    financial_priorities: list[str] = Field(default_factory=list)
    expense_categories_to_protect: list[str] = Field(default_factory=list)
    expense_categories_user_is_willing_to_reduce: list[str] = Field(default_factory=list)
    expense_categories_user_is_willing_to_stop: list[str] = Field(default_factory=list)
    payment_methods_user_will_consider: list[str] = Field(
        default_factory=lambda: ["full_payment", "partial_payment", "installments"]
    )
    max_installment_months: int | None = 6


class AnalyzeRequest(BaseModel):
    request_id: str = "req_custom"
    user_id: str = "user_custom"
    request_date: date
    request_type: str = "purchase"
    requested_amount: Decimal
    desired_completion_date: date | None = None
    allows_partial_payment: bool = True
    request_text: str = ""
    profile: FinancialProfileInput | None = None
    custom_events: list[FinancialEventInput] | None = None
    payment_options: list[PaymentOptionInput] | None = None


class PaymentPlanItem(BaseModel):
    payment_date: str
    amount: float


class BalancePointDTO(BaseModel):
    date: str
    starting_balance: float
    inflows: float
    outflows: float
    ending_balance: float


class ForecastSummaryDTO(BaseModel):
    starting_balance: float
    minimum_balance_required: float
    minimum_projected_balance: float
    minimum_balance_date: str
    is_safe: bool
    currency: str


class AnalyzeResponse(BaseModel):
    request_id: str
    amount_safe_to_pay: float
    affordability_status: str
    recommended_payment_method: str
    payment_plan_raw: str
    payment_plan: list[PaymentPlanItem]
    earliest_date_for_full_payment: str | None
    spending_changes_needed: str
    decision_explanation: str
    decision_source: str = "llm"
    forecast_summary: ForecastSummaryDTO
    balance_points: list[BalancePointDTO]


class ForecastResponse(BaseModel):
    user_id: str
    currency: str
    starting_balance: float
    minimum_balance_required: float
    minimum_projected_balance: float
    minimum_balance_date: str
    is_safe: bool
    points: list[BalancePointDTO]


class UpcomingTransactionDTO(BaseModel):
    event_id: str
    date: str
    description: str
    category: str
    direction: str
    amount: float
    status: str
    is_recurring: bool


class DemoProfileDTO(BaseModel):
    id: str
    name: str
    tagline: str
    description: str
    profile: FinancialProfileInput
    sample_request: AnalyzeRequest
    sample_options: list[PaymentOptionInput]
