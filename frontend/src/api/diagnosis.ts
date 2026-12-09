import type {
  DiagnosisHistoryItem,
  DiagnosisRequest,
  DiagnosisResponse,
  KnowledgeStatsResponse,
  SampleQuestionItem,
} from '../types/diagnosis'

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') ?? ''

export class ApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  })

  if (!response.ok) {
    let message = `请求失败 (${response.status})`
    try {
      const errBody = (await response.json()) as { detail?: unknown }
      if (typeof errBody.detail === 'string' && errBody.detail.trim()) {
        message = errBody.detail
      } else if (Array.isArray(errBody.detail) && errBody.detail.length > 0) {
        const first = errBody.detail[0] as { msg?: string }
        if (first?.msg) {
          message = first.msg
        }
      }
    } catch {
      // Ignore JSON parse failure on error body
    }
    throw new ApiError(message, response.status)
  }

  return (await response.json()) as T
}

export function fetchSamples(): Promise<SampleQuestionItem[]> {
  return requestJson<SampleQuestionItem[]>('/api/samples')
}

export function submitDiagnosis(payload: DiagnosisRequest): Promise<DiagnosisResponse> {
  return requestJson<DiagnosisResponse>('/api/diagnose', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function fetchStats(): Promise<KnowledgeStatsResponse> {
  return requestJson<KnowledgeStatsResponse>('/api/stats')
}

export function fetchHistory(limit = 15, subject?: string): Promise<DiagnosisHistoryItem[]> {
  const params = new URLSearchParams({ limit: String(limit) })
  if (subject && subject.trim()) {
    params.set('subject', subject.trim())
  }
  return requestJson<DiagnosisHistoryItem[]>(`/api/history?${params.toString()}`)
}

export function fetchHealth(): Promise<{ status: string; service: string }> {
  return requestJson<{ status: string; service: string }>('/health')
}
