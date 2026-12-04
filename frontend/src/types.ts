export interface PaymentPlanItem {
  payment_date: string
  amount: number
}

export interface BalancePointDTO {
  date: string
  starting_balance: number
  inflows: number
  outflows: number
  ending_balance: number
}

export interface ForecastSummaryDTO {
  starting_balance: number
  minimum_balance_required: number
  minimum_projected_balance: number
  minimum_balance_date: string
  is_safe: boolean
  currency: string
}

export interface AnalyzeResponse {
  request_id: string
  amount_safe_to_pay: number
  affordability_status: 'affordable_now' | 'affordable_with_plan' | 'affordable_later' | 'not_affordable'
  recommended_payment_method: 'full_payment' | 'partial_payment' | 'installments' | 'wait' | 'not_recommended'
  payment_plan_raw: string
  payment_plan: PaymentPlanItem[]
  earliest_date_for_full_payment: string | null
  spending_changes_needed: string
  decision_explanation: string
  forecast_summary: ForecastSummaryDTO
  balance_points: BalancePointDTO[]
}

export interface FinancialProfileInput {
  user_id: string
  home_currency: string
  current_available_balance: number
  minimum_balance_to_keep: number
  financial_priorities: string[]
  expense_categories_to_protect: string[]
  expense_categories_user_is_willing_to_reduce: string[]
  expense_categories_user_is_willing_to_stop: string[]
  payment_methods_user_will_consider: string[]
  max_installment_months: number | null
}

export interface PaymentOptionInput {
  payment_option_id: string
  request_id: string
  payment_method: string
  payment_amount: number
  number_of_payments: number
  first_payment_date: string
  payment_frequency_days: number | null
  financing_fee: number
  total_payable_amount: number
}

export interface AnalyzeRequest {
  request_id: string
  user_id: string
  request_date: string
  request_type: string
  requested_amount: number
  desired_completion_date: string | null
  allows_partial_payment: boolean
  request_text: string
  profile?: FinancialProfileInput
  payment_options?: PaymentOptionInput[]
}

export interface DemoProfileDTO {
  id: string
  name: string
  tagline: string
  description: string
  profile: FinancialProfileInput
  sample_request: AnalyzeRequest
  sample_options: PaymentOptionInput[]
}

export interface UpcomingTransactionDTO {
  event_id: string
  date: string
  description: string
  category: string
  direction: string
  amount: number
  status: string
  is_recurring: boolean
}

export interface HealthResponse {
  status: string
  engine: string
  version: string
  modes: string[]
  has_llm_key: boolean
}
