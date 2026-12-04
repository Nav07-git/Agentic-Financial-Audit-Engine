import React, { useEffect, useState } from 'react'
import {
  ShieldCheck,
  Activity,
  Layers,
  Sparkles,
  RefreshCw,
  Github,
  AlertCircle,
  FileCheck,
  CheckCircle2,
} from 'lucide-react'
import { fetchDemoProfiles, fetchHealth, analyzePurchase, fetchUpcomingTransactions } from './api'
import type {
  AnalyzeRequest,
  AnalyzeResponse,
  DemoProfileDTO,
  HealthResponse,
  UpcomingTransactionDTO,
} from './types'
import { CashFlowChart } from './components/CashFlowChart'
import { MetricCards } from './components/MetricCards'
import { EvaluationForm } from './components/EvaluationForm'
import { DecisionBreakdown } from './components/DecisionBreakdown'
import { TransactionsList } from './components/TransactionsList'

export const App: React.FC = () => {
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [demoProfiles, setDemoProfiles] = useState<DemoProfileDTO[]>([])
  const [activeScenarioId, setActiveScenarioId] = useState<string>('affordable_now_laptop')
  const [analysis, setAnalysis] = useState<AnalyzeResponse | null>(null)
  const [transactions, setTransactions] = useState<UpcomingTransactionDTO[]>([])
  const [loading, setLoading] = useState<boolean>(true)
  const [error, setError] = useState<string | null>(null)
  const [currentRequest, setCurrentRequest] = useState<AnalyzeRequest | null>(null)

  // Initial load
  useEffect(() => {
    async function init() {
      setLoading(true)
      try {
        const [h, demos] = await Promise.all([
          fetchHealth().catch(() => null),
          fetchDemoProfiles().catch(() => []),
        ])
        setHealth(h)
        setDemoProfiles(demos)

        if (demos.length > 0) {
          const defaultScenario = demos[0]
          setActiveScenarioId(defaultScenario.id)
          const fullReq: AnalyzeRequest = {
            ...defaultScenario.sample_request,
            profile: defaultScenario.profile,
            payment_options: defaultScenario.sample_options,
          }
          setCurrentRequest(fullReq)
          const [analysisRes, txRes] = await Promise.all([
            analyzePurchase(fullReq),
            fetchUpcomingTransactions(defaultScenario.profile.user_id).catch(() => []),
          ])
          setAnalysis(analysisRes)
          setTransactions(txRes)
        }
      } catch (err: any) {
        setError(err.message || 'Failed to initialize engine')
      } finally {
        setLoading(false)
      }
    }
    init()
  }, [])

  // Switch demo scenario
  const handleSelectScenario = async (scenario: DemoProfileDTO) => {
    setActiveScenarioId(scenario.id)
    setLoading(true)
    setError(null)
    try {
      const fullReq: AnalyzeRequest = {
        ...scenario.sample_request,
        profile: scenario.profile,
        payment_options: scenario.sample_options,
      }
      setCurrentRequest(fullReq)
      const [res, txs] = await Promise.all([
        analyzePurchase(fullReq),
        fetchUpcomingTransactions(scenario.profile.user_id).catch(() => []),
      ])
      setAnalysis(res)
      setTransactions(txs)
    } catch (err: any) {
      setError(err.message || 'Failed to evaluate scenario')
    } finally {
      setLoading(false)
    }
  }

  // Handle custom evaluation
  const handleAnalyze = async (req: AnalyzeRequest) => {
    setLoading(true)
    setError(null)
    setCurrentRequest(req)
    try {
      const res = await analyzePurchase(req)
      setAnalysis(res)
      if (req.user_id) {
        const txs = await fetchUpcomingTransactions(req.user_id).catch(() => [])
        setTransactions(txs)
      }
    } catch (err: any) {
      setError(err.message || 'Analysis failed')
    } finally {
      setLoading(false)
    }
  }

  const currency = currentRequest?.profile?.home_currency || 'USD'
  const requestedAmt = currentRequest?.requested_amount || 0

  return (
    <div className="app-layout">
      {/* Top Navigation */}
      <header className="navbar">
        <div className="nav-container">
          <div className="brand">
            <div className="brand-logo">
              <ShieldCheck size={22} className="text-emerald" />
            </div>
            <div>
              <div className="brand-name">
                Buy or Wait? <span className="brand-badge">Agentic Financial Advisor</span>
              </div>
              <div className="brand-tagline">Deterministic 90-Day Cashflow Engine</div>
            </div>
          </div>

          <div className="nav-actions">
            {health ? (
              <div className="health-tag">
                <span className="health-dot"></span>
                <span>API Online (v{health.version})</span>
                {health.has_llm_key && <span className="pill-tag-llm">LLM Vision Active</span>}
              </div>
            ) : (
              <div className="health-tag health-tag-offline">
                <span className="health-dot dot-offline"></span>
                <span>Connecting to Engine...</span>
              </div>
            )}
            <a
              href="https://github.com"
              target="_blank"
              rel="noreferrer"
              className="btn-github"
              title="View Repository"
            >
              <Github size={16} />
              <span>GitHub</span>
            </a>
          </div>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="main-content">
        {/* Preset Persona Quick Bar */}
        <section className="scenarios-section">
          <div className="section-meta-row">
            <span className="section-kicker">Interactive Benchmark Personas:</span>
            <span className="section-note">Click any profile to test live decision paths</span>
          </div>
          <div className="scenario-chips-row">
            {demoProfiles.map((scenario) => {
              const isActive = activeScenarioId === scenario.id
              return (
                <button
                  key={scenario.id}
                  onClick={() => handleSelectScenario(scenario)}
                  className={`scenario-chip ${isActive ? 'chip-active' : ''}`}
                >
                  <span className="chip-name">{scenario.name}</span>
                  <span className="chip-tagline">{scenario.tagline}</span>
                </button>
              )
            })}
          </div>
        </section>

        {/* Error Alert */}
        {error && (
          <div className="error-banner">
            <AlertCircle size={20} />
            <span>{error}</span>
          </div>
        )}

        {/* Top Metric Cards */}
        <MetricCards
          response={analysis}
          requestedAmount={requestedAmt}
          currency={currency}
        />

        {/* Cashflow Chart */}
        {analysis && (
          <section className="section-block">
            <CashFlowChart
              points={analysis.balance_points}
              minimumBalanceRequired={analysis.forecast_summary.minimum_balance_required}
              startingBalance={analysis.forecast_summary.starting_balance}
              currency={analysis.forecast_summary.currency}
              isSafe={analysis.forecast_summary.is_safe}
              minimumBalanceDate={analysis.forecast_summary.minimum_balance_date}
              minimumProjectedBalance={analysis.forecast_summary.minimum_projected_balance}
            />
          </section>
        )}

        {/* Decision Breakdown & Rationale */}
        {analysis && (
          <section className="section-block">
            <DecisionBreakdown response={analysis} currency={currency} />
          </section>
        )}

        {/* Evaluation Form and Transactions Grid */}
        <div className="dashboard-columns">
          <div className="column-left">
            {currentRequest && (
              <EvaluationForm
                initialRequest={currentRequest}
                demoProfiles={demoProfiles}
                onAnalyze={handleAnalyze}
                loading={loading}
              />
            )}
          </div>
          <div className="column-right">
            <TransactionsList transactions={transactions} currency={currency} />
          </div>
        </div>
      </main>

      {/* Footer */}
      <footer className="footer">
        <div className="footer-container">
          <div className="footer-left">
            <p className="footer-text">
              <strong>Buy or Wait?</strong> — HackerRank Orchestrate AI Financial Decision Agent.
            </p>
            <p className="footer-subtext">
              Preserves batch pipeline compatibility (<code>output.csv</code>) while providing interactive full-stack exploration.
            </p>
          </div>
          <div className="footer-right">
            <span className="footer-badge">
              <FileCheck size={14} /> 100% Deterministic Cash Flow Simulation
            </span>
          </div>
        </div>
      </footer>
    </div>
  )
}
export default App
