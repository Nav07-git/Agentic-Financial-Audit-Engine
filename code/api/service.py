"""Service layer integrating the API with the LLM-powered financial decision engine."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import sys
from typing import Any

# Ensure code root is in path
CODE_ROOT = Path(__file__).resolve().parent.parent
if str(CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(CODE_ROOT))

from data.loader import (
    load_exchange_rates,
    load_financial_events,
    load_images,
    load_messages,
    load_payment_options,
    load_profiles,
    load_requests,
)
from data.models import (
    ExchangeRate,
    FinancialEvent,
    FinancialProfile,
    PaymentOption,
    Request,
)
from finance.affordability import (
    calculate_amount_safe_to_pay,
    calculate_earliest_date_for_full_payment,
)
from finance.cashflow import (
    BalancePoint,
    ForecastResult,
    cashflow_treatment,
    events_for_forecast,
    forecast_cash_balance,
)
from agent_tools import extract_receipt_amount
from ai.decision_agent import decide_with_llm
from finance.evidence import resolve_evidence
from finance.planning import FlexibleExpense
from finance.recurrence import detect_and_project_recurring_patterns
from api.schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    BalancePointDTO,
    DemoProfileDTO,
    FinancialEventInput,
    FinancialProfileInput,
    ForecastResponse,
    ForecastSummaryDTO,
    PaymentOptionInput,
    PaymentPlanItem,
    UpcomingTransactionDTO,
)


def _get_dataset_dir() -> Path:
    return CODE_ROOT.parent / "dataset"


def _flexible_expenses(events: list[FinancialEvent], user_id: str, request_date: date) -> tuple[FlexibleExpense, ...]:
    _, projections = detect_and_project_recurring_patterns(
        events=events, user_id=user_id, request_date=request_date,
    )
    grouped: dict[str, list[date]] = defaultdict(list)
    metadata: dict[str, Any] = {}
    for projection in projections:
        flexibility = (projection.flexibility or "").strip().lower()
        if projection.direction != "debit" or flexibility not in {
            "stoppable", "reducible", "reducible_or_stoppable"
        }:
            continue
        grouped[projection.source_event_id].append(projection.event_date)
        metadata[projection.source_event_id] = projection
    return tuple(
        FlexibleExpense(
            event_id=source_id,
            category=projection.category,
            amount=projection.amount,
            minimum_allowed_amount=projection.minimum_allowed_amount,
            occurrences=tuple(sorted(grouped[source_id])),
            is_flexible=True,
            can_stop=(projection.flexibility or "").strip().lower()
            in {"stoppable", "reducible_or_stoppable"},
            can_reduce=(projection.flexibility or "").strip().lower()
            in {"reducible", "reducible_or_stoppable"},
        )
        for source_id, projection in sorted(metadata.items())
    )


def _to_domain_profile(p: FinancialProfileInput) -> FinancialProfile:
    return FinancialProfile(
        user_id=p.user_id,
        home_currency=p.home_currency,
        current_available_balance=Decimal(str(p.current_available_balance)),
        minimum_balance_to_keep=Decimal(str(p.minimum_balance_to_keep)),
        financial_priorities=tuple(p.financial_priorities),
        expense_categories_to_protect=tuple(p.expense_categories_to_protect),
        expense_categories_user_is_willing_to_reduce=tuple(p.expense_categories_user_is_willing_to_reduce),
        expense_categories_user_is_willing_to_stop=tuple(p.expense_categories_user_is_willing_to_stop),
        payment_methods_user_will_consider=tuple(p.payment_methods_user_will_consider),
        max_installment_months=p.max_installment_months,
    )


def _to_domain_event(e: FinancialEventInput) -> FinancialEvent:
    return FinancialEvent(
        event_id=e.event_id,
        user_id=e.user_id,
        event_type=e.event_type,
        description=e.description,
        category=e.category,
        direction=e.direction,
        amount=Decimal(str(e.amount)) if e.amount is not None else None,
        currency=e.currency,
        event_date=e.event_date,
        settlement_date=e.settlement_date,
        status=e.status,
        linked_event_id=e.linked_event_id,
        flexibility=e.flexibility,
        minimum_allowed_amount=Decimal(str(e.minimum_allowed_amount)) if e.minimum_allowed_amount is not None else None,
    )


def _to_domain_option(o: PaymentOptionInput) -> PaymentOption:
    return PaymentOption(
        payment_option_id=o.payment_option_id,
        request_id=o.request_id,
        payment_method=o.payment_method,
        payment_amount=Decimal(str(o.payment_amount)),
        number_of_payments=o.number_of_payments,
        first_payment_date=o.first_payment_date,
        payment_frequency_days=o.payment_frequency_days,
        financing_fee=Decimal(str(o.financing_fee)),
        total_payable_amount=Decimal(str(o.total_payable_amount)),
    )


def _parse_payment_plan(raw_plan: str) -> list[PaymentPlanItem]:
    if not raw_plan or raw_plan == "none":
        return []
    items: list[PaymentPlanItem] = []
    for part in raw_plan.split("|"):
        if ":" in part:
            d_str, amt_str = part.split(":", 1)
            try:
                items.append(PaymentPlanItem(payment_date=d_str, amount=float(amt_str)))
            except ValueError:
                pass
    return items


def run_analysis(req: AnalyzeRequest) -> AnalyzeResponse:
    dataset_dir = _get_dataset_dir()

    # 1. Resolve Profile
    if req.profile:
        profile = _to_domain_profile(req.profile)
    else:
        profiles = load_profiles(dataset_dir)
        profile = profiles.get(req.user_id)
        if not profile:
            profile = FinancialProfile(
                user_id=req.user_id,
                home_currency="USD",
                current_available_balance=Decimal("5000"),
                minimum_balance_to_keep=Decimal("1500"),
                financial_priorities=("emergency_savings",),
                expense_categories_to_protect=("rent", "utilities"),
                expense_categories_user_is_willing_to_reduce=("dining",),
                expense_categories_user_is_willing_to_stop=("streaming",),
                payment_methods_user_will_consider=("full_payment", "partial_payment", "installments"),
                max_installment_months=6,
            )

    # 2. Resolve Domain Request
    domain_req = Request(
        request_id=req.request_id,
        user_id=req.user_id,
        request_date=req.request_date,
        request_type=req.request_type,
        requested_amount=Decimal(str(req.requested_amount)),
        desired_completion_date=req.desired_completion_date,
        allows_partial_payment=req.allows_partial_payment,
        request_text=req.request_text,
    )

    # 3. Resolve Events
    if req.custom_events is not None:
        events = [_to_domain_event(e) for e in req.custom_events]
    else:
        all_events = load_financial_events(dataset_dir)
        events = [e for e in all_events if e.user_id == req.user_id]
        if not events:
            # Generate synthetic recurring anchor history if empty
            r_date = req.request_date
            events = [
                # Salary 30 days ago, 60 days ago
                FinancialEvent(
                    event_id=f"syn_sal_1", user_id=req.user_id, event_type="income",
                    description="Monthly payroll direct deposit", category="salary", direction="credit",
                    amount=Decimal("4500"), currency=profile.home_currency,
                    event_date=r_date - timedelta(days=60), settlement_date=r_date - timedelta(days=60),
                    status="settled", linked_event_id=None, flexibility=None, minimum_allowed_amount=None,
                ),
                FinancialEvent(
                    event_id=f"syn_sal_2", user_id=req.user_id, event_type="income",
                    description="Monthly payroll direct deposit", category="salary", direction="credit",
                    amount=Decimal("4500"), currency=profile.home_currency,
                    event_date=r_date - timedelta(days=30), settlement_date=r_date - timedelta(days=30),
                    status="settled", linked_event_id=None, flexibility=None, minimum_allowed_amount=None,
                ),
                FinancialEvent(
                    event_id=f"syn_sal_3", user_id=req.user_id, event_type="income",
                    description="Monthly payroll direct deposit", category="salary", direction="credit",
                    amount=Decimal("4500"), currency=profile.home_currency,
                    event_date=r_date, settlement_date=r_date,
                    status="settled", linked_event_id=None, flexibility=None, minimum_allowed_amount=None,
                ),
                # Rent recurring
                FinancialEvent(
                    event_id=f"syn_rent_1", user_id=req.user_id, event_type="expense",
                    description="Apartment lease transfer", category="rent", direction="debit",
                    amount=Decimal("1400"), currency=profile.home_currency,
                    event_date=r_date - timedelta(days=60), settlement_date=r_date - timedelta(days=60),
                    status="settled", linked_event_id=None, flexibility="fixed", minimum_allowed_amount=None,
                ),
                FinancialEvent(
                    event_id=f"syn_rent_2", user_id=req.user_id, event_type="expense",
                    description="Apartment lease transfer", category="rent", direction="debit",
                    amount=Decimal("1400"), currency=profile.home_currency,
                    event_date=r_date - timedelta(days=30), settlement_date=r_date - timedelta(days=30),
                    status="settled", linked_event_id=None, flexibility="fixed", minimum_allowed_amount=None,
                ),
                FinancialEvent(
                    event_id=f"syn_rent_3", user_id=req.user_id, event_type="expense",
                    description="Apartment lease transfer", category="rent", direction="debit",
                    amount=Decimal("1400"), currency=profile.home_currency,
                    event_date=r_date, settlement_date=r_date,
                    status="settled", linked_event_id=None, flexibility="fixed", minimum_allowed_amount=None,
                ),
            ]

    # 4. Resolve Payment Options
    if req.payment_options is not None:
        options = [_to_domain_option(o) for o in req.payment_options]
    else:
        all_options = load_payment_options(dataset_dir)
        options = [o for o in all_options if o.request_id == req.request_id]

    # 5. Supporting records
    messages = [m for m in load_messages(dataset_dir) if m.user_id == req.user_id]
    images = [i for i in load_images(dataset_dir) if i.user_id == req.user_id]
    rates = load_exchange_rates(dataset_dir)

    # 6. Execute Financial Forecast & Non-Deterministic LLM Decision Engine
    evidence = resolve_evidence(
        request=domain_req,
        events=events,
        messages=messages,
        images=images,
        exchange_rates=rates,
        home_currency=profile.home_currency,
        image_dir=dataset_dir / "media" / "images",
        image_amount_extractor=extract_receipt_amount,
    )

    forecast = forecast_cash_balance(
        events=list(evidence.events),
        user_id=domain_req.user_id,
        request_date=domain_req.request_date,
        starting_balance=profile.current_available_balance,
        minimum_balance=profile.minimum_balance_to_keep,
    )

    amount_safe = calculate_amount_safe_to_pay(
        requested_amount=domain_req.requested_amount,
        forecast=forecast,
    )

    earliest = calculate_earliest_date_for_full_payment(
        requested_amount=domain_req.requested_amount,
        forecast=forecast,
    )

    final, decision_source = decide_with_llm(
        request=domain_req,
        profile=profile,
        forecast=forecast,
        amount_safe_to_pay=amount_safe,
        earliest_date_for_full_payment=earliest,
        payment_options=options,
        expenses=_flexible_expenses(list(evidence.events), domain_req.user_id, domain_req.request_date),
        evidence_notes=evidence.notes,
    )

    # Map daily points for graph visualization
    balance_dtos = [
        BalancePointDTO(
            date=bp.event_date.isoformat(),
            starting_balance=float(bp.starting_balance),
            inflows=float(bp.inflows),
            outflows=float(bp.outflows),
            ending_balance=float(bp.ending_balance),
        )
        for bp in forecast.balance_points
    ]

    return AnalyzeResponse(
        request_id=final.request_id,
        amount_safe_to_pay=float(final.amount_safe_to_pay),
        affordability_status=final.affordability_status,
        recommended_payment_method=final.recommended_payment_method,
        payment_plan_raw=final.payment_plan,
        payment_plan=_parse_payment_plan(final.payment_plan),
        earliest_date_for_full_payment=(
            final.earliest_date_for_full_payment.isoformat()
            if final.earliest_date_for_full_payment
            else None
        ),
        spending_changes_needed=final.spending_changes_needed,
        decision_explanation=final.decision_explanation,
        decision_source=decision_source,
        forecast_summary=ForecastSummaryDTO(
            starting_balance=float(forecast.starting_balance),
            minimum_balance_required=float(forecast.minimum_balance_required),
            minimum_projected_balance=float(forecast.minimum_projected_balance),
            minimum_balance_date=forecast.minimum_balance_date.isoformat(),
            is_safe=forecast.is_safe,
            currency=profile.home_currency,
        ),
        balance_points=balance_dtos,
    )


def get_forecast_for_user(user_id: str, request_date: date | None = None) -> ForecastResponse:
    dataset_dir = _get_dataset_dir()
    profiles = load_profiles(dataset_dir)
    profile = profiles.get(user_id)
    r_date = request_date or date.today()

    if not profile:
        profile = FinancialProfile(
            user_id=user_id,
            home_currency="USD",
            current_available_balance=Decimal("6000"),
            minimum_balance_to_keep=Decimal("2000"),
            financial_priorities=("emergency_savings",),
            expense_categories_to_protect=("rent", "utilities"),
            expense_categories_user_is_willing_to_reduce=("dining",),
            expense_categories_user_is_willing_to_stop=("streaming",),
            payment_methods_user_will_consider=("full_payment", "partial_payment", "installments"),
            max_installment_months=6,
        )

    all_events = load_financial_events(dataset_dir)
    user_events = [e for e in all_events if e.user_id == user_id]

    forecast = forecast_cash_balance(
        events=user_events,
        user_id=user_id,
        request_date=r_date,
        starting_balance=profile.current_available_balance,
        minimum_balance=profile.minimum_balance_to_keep,
    )

    dtos = [
        BalancePointDTO(
            date=bp.event_date.isoformat(),
            starting_balance=float(bp.starting_balance),
            inflows=float(bp.inflows),
            outflows=float(bp.outflows),
            ending_balance=float(bp.ending_balance),
        )
        for bp in forecast.balance_points
    ]

    return ForecastResponse(
        user_id=user_id,
        currency=profile.home_currency,
        starting_balance=float(forecast.starting_balance),
        minimum_balance_required=float(forecast.minimum_balance_required),
        minimum_projected_balance=float(forecast.minimum_projected_balance),
        minimum_balance_date=forecast.minimum_balance_date.isoformat(),
        is_safe=forecast.is_safe,
        points=dtos,
    )


def get_upcoming_transactions(user_id: str, request_date: date | None = None) -> list[UpcomingTransactionDTO]:
    dataset_dir = _get_dataset_dir()
    all_events = load_financial_events(dataset_dir)
    r_date = request_date or date.today()
    user_events = [e for e in all_events if e.user_id == user_id]

    explicit = events_for_forecast(user_events, user_id=user_id, request_date=r_date)
    dtos: list[UpcomingTransactionDTO] = []
    for e in explicit:
        if e.amount is not None:
            dtos.append(
                UpcomingTransactionDTO(
                    event_id=e.event_id,
                    date=e.event_date.isoformat(),
                    description=f"{e.category.title()} ({e.event_type})",
                    category=e.category,
                    direction=e.direction,
                    amount=float(e.amount),
                    status=e.status,
                    is_recurring=False,
                )
            )

    # Recurring projections
    _, projections = detect_and_project_recurring_patterns(user_events, user_id=user_id, request_date=r_date)
    for p in projections:
        dtos.append(
            UpcomingTransactionDTO(
                event_id=p.projection_id,
                date=p.event_date.isoformat(),
                description=f"Projected {p.category.title()} ({p.event_type})",
                category=p.category,
                direction=p.direction,
                amount=float(p.amount),
                status="projected",
                is_recurring=True,
            )
        )

    dtos.sort(key=lambda t: t.date)
    return dtos[:50]


def get_demo_scenarios() -> list[DemoProfileDTO]:
    """Curated realistic portfolio demo scenarios across all recommendation categories."""
    base_date = date.today()

    return [
        DemoProfileDTO(
            id="affordable_now_laptop",
            name="Maya Chen (Tech Professional)",
            tagline="High Cash Reserve • Laptop Upgrade",
            description="Has $7,200 available balance and a $2,000 required reserve. Evaluates an immediate $1,450 workstation laptop purchase.",
            profile=FinancialProfileInput(
                user_id="demo_maya",
                home_currency="USD",
                current_available_balance=Decimal("7200"),
                minimum_balance_to_keep=Decimal("2000"),
                financial_priorities=["retirement_investment", "emergency_savings"],
                expense_categories_to_protect=["rent", "groceries", "health_insurance"],
                expense_categories_user_is_willing_to_reduce=["dining", "shopping"],
                expense_categories_user_is_willing_to_stop=["streaming"],
                payment_methods_user_will_consider=["full_payment", "partial_payment", "installments"],
                max_installment_months=6,
            ),
            sample_request=AnalyzeRequest(
                request_id="req_laptop_01",
                user_id="demo_maya",
                request_date=base_date,
                request_type="purchase",
                requested_amount=Decimal("1450"),
                desired_completion_date=base_date + timedelta(days=30),
                allows_partial_payment=True,
                request_text="Can I purchase the MacBook Pro workstation today without breaching my emergency safety reserve?",
            ),
            sample_options=[
                PaymentOptionInput(
                    payment_option_id="opt_laptop_inst",
                    request_id="req_laptop_01",
                    payment_method="installments",
                    payment_amount=Decimal("500"),
                    number_of_payments=3,
                    first_payment_date=base_date + timedelta(days=5),
                    payment_frequency_days=30,
                    financing_fee=Decimal("50"),
                    total_payable_amount=Decimal("1500"),
                )
            ],
        ),
        DemoProfileDTO(
            id="installments_camera",
            name="Alex Rivera (Creative Freelancer)",
            tagline="Moderate Cashflow • Camera Kit Financing",
            description="Has $3,400 balance and $1,800 reserve. A $2,700 4K cinema lens kit exceeds immediate safe capacity ($1,600 safe), but 3 installments of $920 keep the reserve protected.",
            profile=FinancialProfileInput(
                user_id="demo_alex",
                home_currency="USD",
                current_available_balance=Decimal("3400"),
                minimum_balance_to_keep=Decimal("1800"),
                financial_priorities=["emergency_savings", "business_equipment"],
                expense_categories_to_protect=["rent", "utilities"],
                expense_categories_user_is_willing_to_reduce=["entertainment"],
                expense_categories_user_is_willing_to_stop=["cloud_storage"],
                payment_methods_user_will_consider=["installments", "partial_payment"],
                max_installment_months=6,
            ),
            sample_request=AnalyzeRequest(
                request_id="req_camera_02",
                user_id="demo_alex",
                request_date=base_date,
                request_type="purchase",
                requested_amount=Decimal("2700"),
                desired_completion_date=base_date + timedelta(days=75),
                allows_partial_payment=False,
                request_text="I need this studio camera kit for client projects. Can I afford installments without risking my rent balance?",
            ),
            sample_options=[
                PaymentOptionInput(
                    payment_option_id="opt_cam_3m",
                    request_id="req_camera_02",
                    payment_method="installments",
                    payment_amount=Decimal("920"),
                    number_of_payments=3,
                    first_payment_date=base_date + timedelta(days=7),
                    payment_frequency_days=30,
                    financing_fee=Decimal("60"),
                    total_payable_amount=Decimal("2760"),
                )
            ],
        ),
        DemoProfileDTO(
            id="partial_payment_tuition",
            name="Jordan Patel (Graduate Student)",
            tagline="Split Schedule • Certification Fee",
            description="Has $2,100 balance with a $1,200 required reserve. Evaluates an $1,800 certification fee where $900 is safe today and the remaining $900 can be paid on salary settlement.",
            profile=FinancialProfileInput(
                user_id="demo_jordan",
                home_currency="USD",
                current_available_balance=Decimal("2100"),
                minimum_balance_to_keep=Decimal("1200"),
                financial_priorities=["education", "debt_repayment"],
                expense_categories_to_protect=["rent", "groceries"],
                expense_categories_user_is_willing_to_reduce=["dining"],
                expense_categories_user_is_willing_to_stop=["gaming_subscription"],
                payment_methods_user_will_consider=["full_payment", "partial_payment"],
                max_installment_months=None,
            ),
            sample_request=AnalyzeRequest(
                request_id="req_tuition_03",
                user_id="demo_jordan",
                request_date=base_date,
                request_type="education",
                requested_amount=Decimal("1800"),
                desired_completion_date=base_date + timedelta(days=60),
                allows_partial_payment=True,
                request_text="Enrolment fee is $1,800. What portion can I pay today and pay the rest next month?",
            ),
            sample_options=[],
        ),
        DemoProfileDTO(
            id="wait_emergency_hvac",
            name="Elena Rostova (Homeowner)",
            tagline="Upcoming Salary Window • Defer Full Payment",
            description="Has $1,650 cash with $1,400 minimum reserve. Immediate $2,800 repair is unsafe today ($250 safe), but confirmed incoming salary in 15 days makes waiting the safest path.",
            profile=FinancialProfileInput(
                user_id="demo_elena",
                home_currency="USD",
                current_available_balance=Decimal("1650"),
                minimum_balance_to_keep=Decimal("1400"),
                financial_priorities=["housing", "emergency_savings"],
                expense_categories_to_protect=["housing", "groceries", "utilities"],
                expense_categories_user_is_willing_to_reduce=["shopping"],
                expense_categories_user_is_willing_to_stop=[],
                payment_methods_user_will_consider=["full_payment"],
                max_installment_months=None,
            ),
            sample_request=AnalyzeRequest(
                request_id="req_hvac_04",
                user_id="demo_elena",
                request_date=base_date,
                request_type="emergency_expense",
                requested_amount=Decimal("2800"),
                desired_completion_date=base_date + timedelta(days=45),
                allows_partial_payment=False,
                request_text="The HVAC quote is $2,800. Should I pay now or wait until my next paycheck arrives?",
            ),
            sample_options=[],
        ),
        DemoProfileDTO(
            id="not_affordable_luxury",
            name="Liam Walker (High-Risk Luxury)",
            tagline="Over-Capacity Spend • Not Recommended",
            description="Has $2,400 balance with a $2,000 minimum reserve. Evaluates an $8,500 luxury holiday expense. Grossly exceeds forecast capacity and breaches all safety boundaries.",
            profile=FinancialProfileInput(
                user_id="demo_liam",
                home_currency="USD",
                current_available_balance=Decimal("2400"),
                minimum_balance_to_keep=Decimal("2000"),
                financial_priorities=["travel"],
                expense_categories_to_protect=["rent", "utilities"],
                expense_categories_user_is_willing_to_reduce=[],
                expense_categories_user_is_willing_to_stop=[],
                payment_methods_user_will_consider=["full_payment", "installments"],
                max_installment_months=3,
            ),
            sample_request=AnalyzeRequest(
                request_id="req_trip_05",
                user_id="demo_liam",
                request_date=base_date,
                request_type="travel",
                requested_amount=Decimal("8500"),
                desired_completion_date=base_date + timedelta(days=30),
                allows_partial_payment=False,
                request_text="Can I book the $8,500 holiday resort trip by the end of this month?",
            ),
            sample_options=[],
        ),
    ]
