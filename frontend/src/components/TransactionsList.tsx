import React from 'react'
import { ArrowDownLeft, ArrowUpRight, Repeat, CalendarCheck } from 'lucide-react'
import type { UpcomingTransactionDTO } from '../types'

interface TransactionsListProps {
  transactions: UpcomingTransactionDTO[]
  currency: string
}

export const TransactionsList: React.FC<TransactionsListProps> = ({ transactions, currency }) => {
  const formatCur = (num: number) =>
    new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: currency || 'USD',
      maximumFractionDigits: 2,
    }).format(num)

  if (!transactions || transactions.length === 0) {
    return (
      <div className="tx-empty-state">
        <p>No upcoming obligations recorded in this window.</p>
      </div>
    )
  }

  return (
    <div className="tx-card">
      <div className="tx-header">
        <div>
          <h4 className="tx-title">Upcoming 90-Day Cash Obligations & Income</h4>
          <p className="tx-subtitle">Projected recurring commitments and confirmed settlement dates</p>
        </div>
        <span className="pill-neutral">{transactions.length} Events</span>
      </div>

      <div className="tx-list">
        {transactions.map((tx) => {
          const isInflow = tx.direction.toLowerCase() === 'credit'
          return (
            <div key={tx.event_id} className="tx-item">
              <div className="tx-left">
                <div className={`tx-icon-wrap ${isInflow ? 'icon-wrap-emerald' : 'icon-wrap-rose'}`}>
                  {isInflow ? <ArrowDownLeft size={16} /> : <ArrowUpRight size={16} />}
                </div>
                <div>
                  <div className="tx-desc-row">
                    <span className="tx-desc">{tx.description}</span>
                    {tx.is_recurring && (
                      <span className="tx-recurring-tag" title="Demonstrated Recurring Pattern">
                        <Repeat size={11} /> Recurring
                      </span>
                    )}
                  </div>
                  <div className="tx-sub-row">
                    <span className="tx-category">{tx.category}</span>
                    <span className="tx-dot">•</span>
                    <span className="tx-date">{tx.date}</span>
                  </div>
                </div>
              </div>

              <div className="tx-right">
                <span className={`tx-amount ${isInflow ? 'text-inflow' : 'text-outflow'}`}>
                  {isInflow ? '+' : '-'}
                  {formatCur(tx.amount)}
                </span>
                <span className={`tx-status-pill pill-${tx.status}`}>
                  {tx.status}
                </span>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
