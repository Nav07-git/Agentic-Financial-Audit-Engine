import React from 'react'
import {
  ShieldCheck,
  ShieldAlert,
  Calendar,
  CreditCard,
  DollarSign,
  TrendingDown,
  Clock,
  Sparkles,
} from 'lucide-react'
import type { AnalyzeResponse } from '../types'

interface MetricCardsProps {
  response: AnalyzeResponse | null
  requestedAmount: number
  currency: string
}

export const MetricCards: React.FC<MetricCardsProps> = ({ response, requestedAmount, currency }) => {
  if (!response) {
    return (
      <div className="metric-cards-grid">
        <div className="metric-card metric-card-empty">
          <p>Awaiting Financial Evaluation...</p>
        </div>
      </div>
    )
  }

  const formatCur = (num: number) =>
    new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: currency || 'USD',
      maximumFractionDigits: 2,
    }).format(num)

  const {
    amount_safe_to_pay,
    affordability_status,
    recommended_payment_method,
    earliest_date_for_full_payment,
    forecast_summary,
  } = response

  const safePercentage = requestedAmount > 0 ? Math.min(100, Math.round((amount_safe_to_pay / requestedAmount) * 100)) : 100

  // Status mapping
  const statusMeta = {
    affordable_now: {
      label: 'Affordable Now',
      color: 'emerald',
      bgClass: 'card-emerald',
      badgeClass: 'badge-emerald',
      icon: <ShieldCheck className="icon-emerald" size={24} />,
      desc: 'Full expense safe today without optional spending cuts',
    },
    affordable_with_plan: {
      label: 'Affordable with Plan',
      color: 'sky',
      bgClass: 'card-sky',
      badgeClass: 'badge-sky',
      icon: <CreditCard className="icon-sky" size={24} />,
      desc: 'Safe via structured installment or partial payments',
    },
    affordable_later: {
      label: 'Affordable Later',
      color: 'amber',
      bgClass: 'card-amber',
      badgeClass: 'badge-amber',
      icon: <Clock className="icon-amber" size={24} />,
      desc: 'Unsafe today, but fully safe on projected date',
    },
    not_affordable: {
      label: 'Not Affordable',
      color: 'rose',
      bgClass: 'card-rose',
      badgeClass: 'badge-rose',
      icon: <ShieldAlert className="icon-rose" size={24} />,
      desc: 'Breaches required safety reserve within 90 days',
    },
  }[affordability_status] || {
    label: affordability_status,
    color: 'gray',
    bgClass: 'card-gray',
    badgeClass: 'badge-gray',
    icon: <ShieldAlert size={24} />,
    desc: 'Evaluated decision',
  }

  // Method mapping
  const methodLabel = {
    full_payment: 'Pay in Full',
    partial_payment: 'Partial Payment Plan',
    installments: 'Installment Offer',
    wait: 'Wait for Earliest Date',
    not_recommended: 'Do Not Proceed',
  }[recommended_payment_method] || recommended_payment_method

  const currentCushion = forecast_summary.minimum_projected_balance - forecast_summary.minimum_balance_required

  return (
    <div className="metric-cards-grid">
      {/* 1. Safe to Pay Today */}
      <div className="metric-card">
        <div className="metric-card-header">
          <span className="metric-label">Safe to Pay Today</span>
          <div className="metric-icon-wrap icon-wrap-emerald">
            <DollarSign size={20} />
          </div>
        </div>
        <div className="metric-value metric-value-emerald">{formatCur(amount_safe_to_pay)}</div>
        <div className="metric-footer">
          <div className="progress-bar-bg">
            <div className="progress-bar-fill" style={{ width: `${safePercentage}%` }}></div>
          </div>
          <span className="metric-caption">
            {safePercentage}% of requested {formatCur(requestedAmount)}
          </span>
        </div>
      </div>

      {/* 2. Affordability Status */}
      <div className={`metric-card ${statusMeta.bgClass}`}>
        <div className="metric-card-header">
          <span className="metric-label">Affordability Verdict</span>
          <div className="metric-icon-wrap">{statusMeta.icon}</div>
        </div>
        <div className="metric-value-wrap">
          <span className={`status-badge-lg ${statusMeta.badgeClass}`}>{statusMeta.label}</span>
        </div>
        <p className="metric-caption">{statusMeta.desc}</p>
      </div>

      {/* 3. Recommended Payment Method */}
      <div className="metric-card">
        <div className="metric-card-header">
          <span className="metric-label">Recommended Strategy</span>
          <div className="metric-icon-wrap icon-wrap-indigo">
            <Sparkles size={20} />
          </div>
        </div>
        <div className="metric-value metric-value-indigo">{methodLabel}</div>
        <p className="metric-caption">
          {recommended_payment_method === 'installments'
            ? 'Financing schedule preserves daily liquidity'
            : recommended_payment_method === 'wait'
            ? 'Full capacity deferred to confirmed income date'
            : 'Optimal lowest-cost plan selected'}
        </p>
      </div>

      {/* 4. Earliest Safe Full Payment Date */}
      <div className="metric-card">
        <div className="metric-card-header">
          <span className="metric-label">Earliest Full Payment Date</span>
          <div className="metric-icon-wrap icon-wrap-amber">
            <Calendar size={20} />
          </div>
        </div>
        <div className="metric-value metric-value-amber">
          {earliest_date_for_full_payment || 'Beyond 90 Days'}
        </div>
        <p className="metric-caption">
          {earliest_date_for_full_payment
            ? 'Independent mathematical full capacity date'
            : 'Unsafe as single payment within forecast window'}
        </p>
      </div>

      {/* 5. 90-Day Liquidity Cushion */}
      <div className="metric-card">
        <div className="metric-card-header">
          <span className="metric-label">Forecast Safety Cushion</span>
          <div className="metric-icon-wrap icon-wrap-sky">
            <TrendingDown size={20} />
          </div>
        </div>
        <div className={`metric-value ${currentCushion >= 0 ? 'text-safe' : 'text-danger'}`}>
          {formatCur(Math.max(0, currentCushion))}
        </div>
        <p className="metric-caption">
          Above {formatCur(forecast_summary.minimum_balance_required)} required reserve
        </p>
      </div>
    </div>
  )
}
