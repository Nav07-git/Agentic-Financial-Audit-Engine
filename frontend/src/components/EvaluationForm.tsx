import React, { useState } from 'react'
import {
  SlidersHorizontal,
  Upload,
  CheckCircle2,
  AlertCircle,
  FileText,
  DollarSign,
  Calendar,
  Layers,
  ArrowRight,
} from 'lucide-react'
import type {
  AnalyzeRequest,
  DemoProfileDTO,
  FinancialProfileInput,
  PaymentOptionInput,
} from '../types'
import { uploadReceipt } from '../api'

interface EvaluationFormProps {
  initialRequest: AnalyzeRequest
  demoProfiles: DemoProfileDTO[]
  onAnalyze: (req: AnalyzeRequest) => void
  loading: boolean
}

export const EvaluationForm: React.FC<EvaluationFormProps> = ({
  initialRequest,
  demoProfiles,
  onAnalyze,
  loading,
}) => {
  const [request, setRequest] = useState<AnalyzeRequest>(initialRequest)
  const [profile, setProfile] = useState<FinancialProfileInput>(
    initialRequest.profile || {
      user_id: 'user_custom',
      home_currency: 'USD',
      current_available_balance: 6000,
      minimum_balance_to_keep: 2000,
      financial_priorities: ['emergency_savings', 'retirement'],
      expense_categories_to_protect: ['rent', 'utilities', 'groceries'],
      expense_categories_user_is_willing_to_reduce: ['dining'],
      expense_categories_user_is_willing_to_stop: ['streaming'],
      payment_methods_user_will_consider: ['full_payment', 'partial_payment', 'installments'],
      max_installment_months: 6,
    }
  )

  const [paymentOptions, setPaymentOptions] = useState<PaymentOptionInput[]>(
    initialRequest.payment_options || []
  )

  const [showAdvanced, setShowAdvanced] = useState(false)
  const [receiptFile, setReceiptFile] = useState<File | null>(null)
  const [uploadState, setUploadState] = useState<{
    uploading: boolean
    error: string | null
    result: any | null
  }>({ uploading: false, error: null, result: null })

  // Handle Scenario preset selection
  const handleSelectScenario = (scenarioId: string) => {
    const found = demoProfiles.find((p) => p.id === scenarioId)
    if (!found) return
    setRequest({
      ...found.sample_request,
      profile: found.profile,
      payment_options: found.sample_options,
    })
    setProfile(found.profile)
    setPaymentOptions(found.sample_options)
    setReceiptFile(null)
    setUploadState({ uploading: false, error: null, result: null })
  }

  // Handle receipt upload
  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setReceiptFile(file)
    setUploadState({ uploading: true, error: null, result: null })
    try {
      const res = await uploadReceipt(file)
      setUploadState({ uploading: false, error: null, result: res })
      if (res.extracted_amount !== null && res.extracted_amount > 0) {
        setRequest((prev) => ({ ...prev, requested_amount: res.extracted_amount }))
      }
    } catch (err: any) {
      setUploadState({ uploading: false, error: err.message || 'Upload failed', result: null })
    }
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    onAnalyze({
      ...request,
      profile,
      payment_options: paymentOptions,
    })
  }

  return (
    <div className="eval-card">
      <div className="eval-header">
        <div>
          <h3 className="eval-title">Expense & Purchase Evaluation</h3>
          <p className="eval-subtitle">Simulate real-world financial decisions against deterministic cashflow constraints</p>
        </div>

        {/* Demo Scenario Select */}
        {demoProfiles.length > 0 && (
          <div className="scenario-selector">
            <span className="scenario-label">Load Portfolio Scenario:</span>
            <select
              className="scenario-select"
              onChange={(e) => handleSelectScenario(e.target.value)}
              defaultValue=""
            >
              <option value="" disabled>
                Select a benchmark persona...
              </option>
              {demoProfiles.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.tagline})
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      <form onSubmit={handleSubmit} className="eval-form">
        {/* Main Request Row */}
        <div className="form-grid">
          <div className="form-group">
            <label className="input-label">
              <DollarSign size={15} /> Requested Amount ({profile.home_currency})
            </label>
            <input
              type="number"
              min="0"
              step="any"
              className="text-input input-highlight"
              value={request.requested_amount}
              onChange={(e) =>
                setRequest({ ...request, requested_amount: parseFloat(e.target.value) || 0 })
              }
              required
            />
          </div>

          <div className="form-group">
            <label className="input-label">
              <Calendar size={15} /> Evaluation Date
            </label>
            <input
              type="date"
              className="text-input"
              value={request.request_date}
              onChange={(e) => setRequest({ ...request, request_date: e.target.value })}
              required
            />
          </div>

          <div className="form-group">
            <label className="input-label">
              <Calendar size={15} /> Desired Completion Date
            </label>
            <input
              type="date"
              className="text-input"
              value={request.desired_completion_date || ''}
              onChange={(e) =>
                setRequest({
                  ...request,
                  desired_completion_date: e.target.value || null,
                })
              }
            />
          </div>

          <div className="form-group">
            <label className="input-label">
              <Layers size={15} /> Expense Category
            </label>
            <select
              className="text-input"
              value={request.request_type}
              onChange={(e) => setRequest({ ...request, request_type: e.target.value })}
            >
              <option value="purchase">Purchase (Equipment, Tech, Goods)</option>
              <option value="education">Education & Courses</option>
              <option value="travel">Travel & Transport</option>
              <option value="emergency_expense">Emergency Repair</option>
              <option value="housing">Housing & Lease Deposit</option>
              <option value="debt_repayment">Debt / Loan Repayment</option>
              <option value="family_transfer">Family Transfer</option>
              <option value="investment">Investment Contribution</option>
              <option value="other">Other Expense</option>
            </select>
          </div>
        </div>

        {/* Text and Toggle Row */}
        <div className="form-row-flexible">
          <div className="form-group flex-1">
            <label className="input-label">Purchase Query / Notes</label>
            <input
              type="text"
              className="text-input"
              placeholder="e.g. Can I afford this workstation laptop without dipping below my reserve?"
              value={request.request_text}
              onChange={(e) => setRequest({ ...request, request_text: e.target.value })}
            />
          </div>

          <div className="form-group checkbox-group">
            <label className="checkbox-label">
              <input
                type="checkbox"
                className="checkbox-input"
                checked={request.allows_partial_payment}
                onChange={(e) =>
                  setRequest({ ...request, allows_partial_payment: e.target.checked })
                }
              />
              <span>Allows Partial Payment (Split today & later)</span>
            </label>
          </div>
        </div>

        {/* Receipt Upload Dropzone */}
        <div className="receipt-box">
          <div className="receipt-header">
            <span className="receipt-title">
              <Upload size={16} /> Optional Receipt / Invoice Verification
            </span>
            <span className="receipt-hint">PNG, JPEG, WebP (Max 5MB)</span>
          </div>

          <div className="receipt-controls">
            <label className="btn-file-upload">
              Choose Receipt File
              <input type="file" accept="image/*" onChange={handleFileChange} />
            </label>
            {receiptFile && <span className="receipt-file-name">{receiptFile.name}</span>}
          </div>

          {uploadState.uploading && (
            <div className="upload-alert alert-loading">
              <span>Extracting and verifying invoice totals...</span>
            </div>
          )}

          {uploadState.error && (
            <div className="upload-alert alert-error">
              <AlertCircle size={16} />
              <span>{uploadState.error}</span>
            </div>
          )}

          {uploadState.result && (
            <div className="upload-alert alert-success">
              <CheckCircle2 size={16} />
              <span>{uploadState.result.message}</span>
            </div>
          )}
        </div>

        {/* Advanced Profile Controls Toggle */}
        <div className="advanced-toggle-bar">
          <button
            type="button"
            className="btn-toggle-advanced"
            onClick={() => setShowAdvanced(!showAdvanced)}
          >
            <SlidersHorizontal size={15} />
            <span>{showAdvanced ? 'Hide Financial Profile Settings' : 'Customize User Financial Profile & Limits'}</span>
          </button>
        </div>

        {/* Advanced Drawer */}
        {showAdvanced && (
          <div className="advanced-drawer">
            <h4 className="advanced-title">User Financial Profile & Safeguards</h4>
            <div className="form-grid">
              <div className="form-group">
                <label className="input-label">Current Available Balance</label>
                <input
                  type="number"
                  min="0"
                  step="any"
                  className="text-input"
                  value={profile.current_available_balance}
                  onChange={(e) =>
                    setProfile({
                      ...profile,
                      current_available_balance: parseFloat(e.target.value) || 0,
                    })
                  }
                />
              </div>

              <div className="form-group">
                <label className="input-label">Minimum Balance to Keep (Protected Floor)</label>
                <input
                  type="number"
                  min="0"
                  step="any"
                  className="text-input text-danger-input"
                  value={profile.minimum_balance_to_keep}
                  onChange={(e) =>
                    setProfile({
                      ...profile,
                      minimum_balance_to_keep: parseFloat(e.target.value) || 0,
                    })
                  }
                />
              </div>

              <div className="form-group">
                <label className="input-label">Currency</label>
                <select
                  className="text-input"
                  value={profile.home_currency}
                  onChange={(e) => setProfile({ ...profile, home_currency: e.target.value })}
                >
                  <option value="USD">USD ($)</option>
                  <option value="EUR">EUR (€)</option>
                  <option value="INR">INR (₹)</option>
                  <option value="ZAR">ZAR (R)</option>
                  <option value="IDR">IDR (Rp)</option>
                </select>
              </div>

              <div className="form-group">
                <label className="input-label">Max Installment Months</label>
                <input
                  type="number"
                  min="1"
                  max="36"
                  className="text-input"
                  value={profile.max_installment_months || ''}
                  onChange={(e) =>
                    setProfile({
                      ...profile,
                      max_installment_months: parseInt(e.target.value) || null,
                    })
                  }
                />
              </div>
            </div>

            {/* Configured Installment Offer */}
            {paymentOptions.length > 0 && (
              <div className="options-box">
                <h5 className="options-title">Configured Provider Payment Options:</h5>
                {paymentOptions.map((opt, i) => (
                  <div key={i} className="option-badge">
                    <span>
                      {opt.number_of_payments} payments of ${opt.payment_amount} (Fee: ${opt.financing_fee}, Total: $
                      {opt.total_payable_amount})
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Submit Button */}
        <div className="form-actions">
          <button type="submit" className="btn-primary" disabled={loading}>
            {loading ? (
              <span>Running 90-Day Simulation...</span>
            ) : (
              <>
                <span>Evaluate Purchase Capacity</span>
                <ArrowRight size={18} />
              </>
            )}
          </button>
        </div>
      </form>
    </div>
  )
}
