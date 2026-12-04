import type {
  AnalyzeRequest,
  AnalyzeResponse,
  DemoProfileDTO,
  HealthResponse,
  UpcomingTransactionDTO,
} from './types'

const API_BASE = '/api'

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE}/health`)
  if (!res.ok) throw new Error(`Health check failed: ${res.statusText}`)
  return res.json()
}

export async function fetchDemoProfiles(): Promise<DemoProfileDTO[]> {
  const res = await fetch(`${API_BASE}/demo-profiles`)
  if (!res.ok) throw new Error(`Failed to fetch demo profiles: ${res.statusText}`)
  return res.json()
}

export async function analyzePurchase(req: AnalyzeRequest): Promise<AnalyzeResponse> {
  const res = await fetch(`${API_BASE}/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
  })
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}))
    throw new Error(errorData.detail || `Analysis failed: ${res.statusText}`)
  }
  return res.json()
}

export async function fetchUpcomingTransactions(userId: string): Promise<UpcomingTransactionDTO[]> {
  const res = await fetch(`${API_BASE}/transactions/upcoming?user_id=${encodeURIComponent(userId)}`)
  if (!res.ok) throw new Error(`Failed to fetch upcoming transactions: ${res.statusText}`)
  return res.json()
}

export async function uploadReceipt(file: File): Promise<{
  filename: string
  size_bytes: number
  status: string
  extracted_amount: number | null
  requires_user_confirmation: boolean
  message: string
}> {
  const formData = new FormData()
  formData.append('file', file)
  const res = await fetch(`${API_BASE}/receipts/upload`, {
    method: 'POST',
    body: formData,
  })
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}))
    throw new Error(errorData.detail || `Receipt upload failed: ${res.statusText}`)
  }
  return res.json()
}
