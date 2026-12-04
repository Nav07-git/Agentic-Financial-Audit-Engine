import React from 'react'
import {
  CheckCircle,
  Calendar,
  AlertTriangle,
  Info,
  Layers,
  ArrowDownRight,
  ShieldCheck,
} from 'lucide-react'
import type { AnalyzeResponse } from '../types'

interface DecisionBreakdownProps {
  response: AnalyzeResponse | null
  currency: string
}

export const DecisionBreakdown: React.FC<DecisionBreakdownProps> = ({ response, currency }) => {
  if (!response) return null

  const formatCur = (num: number) =>
    new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: currency || 'USD',
      maximumFractionDigits: 2,
    }).format(num)

  const {
    decision_explanation,
    payment_plan,
    payment_plan_raw,
    spending_changes_needed,
    recommended_payment_method,
    affordability_status,
    forecast_summary,
  } = response

  const totalPlanAmount = payment_plan.reduce((sum, item) => sum + item.amount, 0)

  // Parse spending changes
  const spendingChangesList =
    spending_changes_needed && spending_changes_needed !== 'none'
      ? spending_changes_needed.split('|')
      : []

  return (
    <div className="breakdown-grid">
      {/* 1. Grounded Explanation Card */}
      <div className="breakdown-card">
        <div className="breakdown-card-header">
          <div className="breakdown-title-wrap">
            <Info className="icon-indigo" size={20} />
            <h4 className="breakdown-title">Engine Decision & Grounded Rationale</h4>
          </div>
          <span className="breakdown-engine-badge">Deterministic Engine</span>
        </div>
        <p className="breakdown-explanation-text">{decision_explanation}</p>

        {/* Verification Checklist */}
        <div className="verification-checklist">
          <h5 className="checklist-heading">Deterministic Safety Guarantees:</h5>
          <div className="checklist-item">
            <CheckCircle className="icon-emerald" size={16} />
            <span>
              <strong>Minimum Reserve Protected:</strong> Ending balance never falls below{' '}
              {formatCur(forecast_summary.minimum_balance_required)} on any day.
            </span>
          </div>
          <div className="checklist-item">
            <CheckCircle className="icon-emerald" size={16} />
            <span>
              <strong>Conservative Inflow Accounting:</strong> Only settled funds & confirmed salary included; pending credits strictly excluded.
            </span>
          </div>
          <div className="checklist-item">
            <CheckCircle className="icon-emerald" size={16} />
            <span>
              <strong>Priority Plan Ranking:</strong> Plan adheres to deadline $\rightarrow$ zero-cuts $\rightarrow$ lowest total cost precedence.
            </span>
          </div>
        </div>
      </div>

      {/* 2. Structured Payment Schedule Card */}
      <div className="breakdown-card">
        <div className="breakdown-card-header">
          <div className="breakdown-title-wrap">
            <Calendar className="icon-emerald" size={20} />
            <h4 className="breakdown-title">Recommended Payment Plan Schedule</h4>
          </div>
          {payment_plan.length > 0 && (
            <span className="pill-neutral">Total: {formatCur(totalPlanAmount)}</span>
          )}
        </div>

        {payment_plan.length === 0 ? (
          <div className="plan-empty-state">
            <ArrowDownRight className="icon-muted" size={24} />
            <p>
              {recommended_payment_method === 'not_recommended'
                ? 'No payment plan recommended: expense cannot be completed safely without breaching reserve.'
                : 'No immediate payments scheduled.'}
            </p>
          </div>
        ) : (
          <div className="plan-table-wrapper">
            <table className="plan-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Payment Date</th>
                  <th>Scheduled Amount</th>
                  <th>Plan Step</th>
                </tr>
              </thead>
              <tbody>
                {payment_plan.map((item, index) => (
                  <tr key={index}>
                    <td className="plan-index">{index + 1}</td>
                    <td className="plan-date">{item.payment_date}</td>
                    <td className="plan-amount">{formatCur(item.amount)}</td>
                    <td>
                      <span className="plan-step-pill">
                        {index === 0 ? 'Initial Payment' : `Payment ${index + 1}`}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Spending changes callout */}
        {spendingChangesList.length > 0 && (
          <div className="spending-changes-box">
            <div className="changes-header">
              <AlertTriangle className="icon-amber" size={16} />
              <span>Required Flexible Spending Adjustments ({spendingChangesList.length})</span>
            </div>
            <ul className="changes-list">
              {spendingChangesList.map((ch, idx) => (
                <li key={idx} className="change-item">
                  <code>{ch}</code>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  )
}
