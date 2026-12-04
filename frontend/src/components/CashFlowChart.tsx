import React, { useState } from 'react'
import type { BalancePointDTO } from '../types'

interface CashFlowChartProps {
  points: BalancePointDTO[]
  minimumBalanceRequired: number
  startingBalance: number
  currency: string
  isSafe: boolean
  minimumBalanceDate: string
  minimumProjectedBalance: number
}

export const CashFlowChart: React.FC<CashFlowChartProps> = ({
  points,
  minimumBalanceRequired,
  currency,
  isSafe,
  minimumBalanceDate,
  minimumProjectedBalance,
}) => {
  const [hoverIndex, setHoverIndex] = useState<number | null>(null)

  if (!points || points.length === 0) {
    return (
      <div className="chart-empty-state">
        <p>No 90-day cashflow data available yet.</p>
      </div>
    )
  }

  // Calculate scales
  const allValues = points.flatMap((p) => [p.ending_balance, minimumBalanceRequired])
  const minVal = Math.max(0, Math.min(...allValues) * 0.85)
  const maxVal = Math.max(...allValues) * 1.15
  const valueRange = maxVal - minVal || 1

  const width = 800
  const height = 300
  const padding = { top: 30, right: 30, bottom: 40, left: 65 }
  const innerWidth = width - padding.left - padding.right
  const innerHeight = height - padding.top - padding.bottom

  const getX = (index: number) => padding.left + (index / (points.length - 1)) * innerWidth
  const getY = (val: number) => padding.top + innerHeight - ((val - minVal) / valueRange) * innerHeight

  // Generate SVG path for line
  const linePath = points
    .map((p, i) => `${i === 0 ? 'M' : 'L'} ${getX(i).toFixed(1)} ${getY(p.ending_balance).toFixed(1)}`)
    .join(' ')

  // Generate Area Path
  const areaPath = `${linePath} L ${getX(points.length - 1).toFixed(1)} ${padding.top + innerHeight} L ${padding.left} ${
    padding.top + innerHeight
  } Z`

  const minFloorY = getY(minimumBalanceRequired)

  const hoveredPoint = hoverIndex !== null ? points[hoverIndex] : null

  // Format currency
  const formatCur = (num: number) =>
    new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: currency || 'USD',
      maximumFractionDigits: 0,
    }).format(num)

  // Find lowest point index
  const lowestPointIndex = points.findIndex((p) => p.date === minimumBalanceDate)

  return (
    <div className="chart-container">
      <div className="chart-header">
        <div>
          <h3 className="chart-title">90-Day Cash Flow Projection & Safety Floor</h3>
          <p className="chart-subtitle">
            Daily balance trajectory simulated against required minimum reserve ({formatCur(minimumBalanceRequired)})
          </p>
        </div>
        <div className="chart-badges">
          <span className={`status-pill ${isSafe ? 'pill-safe' : 'pill-danger'}`}>
            <span className="status-dot"></span>
            {isSafe ? 'Minimum Reserve Intact' : 'Reserve Breached'}
          </span>
          <span className="pill-neutral">
            Lowest Point: {formatCur(minimumProjectedBalance)} on {minimumBalanceDate}
          </span>
        </div>
      </div>

      <div className="svg-wrapper">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="cashflow-svg"
          onMouseLeave={() => setHoverIndex(null)}
        >
          <defs>
            <linearGradient id="balanceGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#10b981" stopOpacity="0.35" />
              <stop offset="70%" stopColor="#10b981" stopOpacity="0.05" />
              <stop offset="100%" stopColor="#10b981" stopOpacity="0.0" />
            </linearGradient>
            <linearGradient id="lineStroke" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#34d399" />
              <stop offset="50%" stopColor="#10b981" />
              <stop offset="100%" stopColor="#059669" />
            </linearGradient>
            <filter id="glow" x="-20%" y="-20%" width="140%" height="140%">
              <feDropShadow dx="0" dy="2" stdDeviation="3" floodColor="#10b981" floodOpacity="0.4" />
            </filter>
          </defs>

          {/* Grid lines */}
          {[0, 0.25, 0.5, 0.75, 1].map((pct, idx) => {
            const y = padding.top + innerHeight * (1 - pct)
            const val = minVal + valueRange * pct
            return (
              <g key={idx}>
                <line
                  x1={padding.left}
                  y1={y}
                  x2={width - padding.right}
                  y2={y}
                  stroke="#1f293d"
                  strokeDasharray="3 3"
                  strokeWidth="1"
                />
                <text x={padding.left - 8} y={y + 4} fill="#64748b" fontSize="10" textAnchor="end">
                  {formatCur(val)}
                </text>
              </g>
            )
          })}

          {/* Area Fill */}
          <path d={areaPath} fill="url(#balanceGradient)" />

          {/* Balance Line */}
          <path
            d={linePath}
            fill="none"
            stroke="url(#lineStroke)"
            strokeWidth="2.5"
            strokeLinecap="round"
            filter="url(#glow)"
          />

          {/* Minimum Balance Required Floor Line */}
          <line
            x1={padding.left}
            y1={minFloorY}
            x2={width - padding.right}
            y2={minFloorY}
            stroke="#f43f5e"
            strokeWidth="1.8"
            strokeDasharray="5 4"
          />
          <text
            x={width - padding.right}
            y={minFloorY - 6}
            fill="#f43f5e"
            fontSize="10"
            textAnchor="end"
            fontWeight="600"
          >
            Required Reserve: {formatCur(minimumBalanceRequired)}
          </text>

          {/* Highlight lowest point */}
          {lowestPointIndex >= 0 && (
            <g>
              <circle
                cx={getX(lowestPointIndex)}
                cy={getY(points[lowestPointIndex].ending_balance)}
                r="5"
                fill={isSafe ? '#10b981' : '#f43f5e'}
                stroke="#090d16"
                strokeWidth="2"
              />
            </g>
          )}

          {/* Interactive cursor line and points */}
          {hoverIndex !== null && hoveredPoint && (
            <g>
              <line
                x1={getX(hoverIndex)}
                y1={padding.top}
                x2={getX(hoverIndex)}
                y2={padding.top + innerHeight}
                stroke="#38bdf8"
                strokeWidth="1.5"
                strokeDasharray="2 2"
              />
              <circle
                cx={getX(hoverIndex)}
                cy={getY(hoveredPoint.ending_balance)}
                r="6"
                fill="#38bdf8"
                stroke="#090d16"
                strokeWidth="2.5"
              />
            </g>
          )}

          {/* Transparent hit boxes for mouse tracking */}
          {points.map((_, idx) => {
            const x = getX(idx)
            const prevX = idx > 0 ? getX(idx - 1) : padding.left
            const nextX = idx < points.length - 1 ? getX(idx + 1) : width - padding.right
            const hitWidth = (nextX - prevX) / 2
            return (
              <rect
                key={idx}
                x={x - hitWidth}
                y={padding.top}
                width={hitWidth * 2}
                height={innerHeight}
                fill="transparent"
                style={{ cursor: 'crosshair' }}
                onMouseEnter={() => setHoverIndex(idx)}
              />
            )
          })}
        </svg>

        {/* Floating Tooltip */}
        {hoveredPoint && hoverIndex !== null && (
          <div
            className="chart-tooltip"
            style={{
              left: `${(getX(hoverIndex) / width) * 100}%`,
              top: `${(getY(hoveredPoint.ending_balance) / height) * 100}%`,
            }}
          >
            <div className="tooltip-date">{hoveredPoint.date}</div>
            <div className="tooltip-row">
              <span>Ending Balance:</span>
              <strong className="tooltip-val-balance">{formatCur(hoveredPoint.ending_balance)}</strong>
            </div>
            {hoveredPoint.inflows > 0 && (
              <div className="tooltip-row">
                <span>Inflows:</span>
                <span className="tooltip-val-inflow">+{formatCur(hoveredPoint.inflows)}</span>
              </div>
            )}
            {hoveredPoint.outflows > 0 && (
              <div className="tooltip-row">
                <span>Outflows:</span>
                <span className="tooltip-val-outflow">-{formatCur(hoveredPoint.outflows)}</span>
              </div>
            )}
            <div className="tooltip-row tooltip-safety">
              <span>Safety Cushion:</span>
              <span className={hoveredPoint.ending_balance >= minimumBalanceRequired ? 'text-safe' : 'text-danger'}>
                {formatCur(hoveredPoint.ending_balance - minimumBalanceRequired)}
              </span>
            </div>
          </div>
        )}
      </div>

      <div className="chart-legend">
        <div className="legend-item">
          <span className="legend-indicator indicator-balance"></span>
          <span>Projected Cash Balance</span>
        </div>
        <div className="legend-item">
          <span className="legend-indicator indicator-reserve"></span>
          <span>Minimum Reserve Floor</span>
        </div>
        <div className="legend-item">
          <span className="legend-indicator indicator-hover"></span>
          <span>Hover for Day Breakdown</span>
        </div>
      </div>
    </div>
  )
}
