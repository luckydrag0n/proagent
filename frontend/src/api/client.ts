import type {
  AdvisorInput,
  AdvisorReport,
  HealthStatus,
  ProgressEvent,
} from '../types/advisor'

const API_BASE = '/api'

export async function fetchHealth(): Promise<HealthStatus> {
  const res = await fetch(`${API_BASE}/health`)
  if (!res.ok) throw new Error(`Health check failed (${res.status})`)
  return res.json()
}

export async function fetchReports(): Promise<AdvisorReport[]> {
  const res = await fetch(`${API_BASE}/reports`)
  if (!res.ok) throw new Error(`Failed to fetch reports (${res.status})`)
  return res.json()
}

export async function deleteReport(reportId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/reports/${encodeURIComponent(reportId)}`, {
    method: 'DELETE',
  })
  if (!res.ok) throw new Error(`Failed to delete report (${res.status})`)
}

export async function streamAnalyzeBatch(
  payload: {
    advisors: AdvisorInput[]
    user_background: string
    force_refresh: boolean
  },
  onEvent: (event: ProgressEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`${API_BASE}/analyze/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  })

  if (!res.ok || !res.body) {
    const errText = await res.text().catch(() => '')
    throw new Error(`分析请求失败 (${res.status}): ${errText || res.statusText}`)
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    const chunks = buffer.split('\n\n')
    buffer = chunks.pop() ?? ''

    for (const chunk of chunks) {
      const lines = chunk.split('\n')
      let dataStr = ''
      for (const line of lines) {
        if (line.startsWith('data:')) {
          dataStr += line.slice(5).trim()
        }
      }
      if (!dataStr) continue
      try {
        const parsed = JSON.parse(dataStr) as ProgressEvent
        onEvent(parsed)
      } catch {
        // Ignore malformed partial frame
      }
    }
  }
}

export function getMarkdownExportUrl(reportId: string): string {
  return `${API_BASE}/reports/${encodeURIComponent(reportId)}/export/markdown`
}

export async function downloadCsvExport(reportIds: string[]): Promise<void> {
  const res = await fetch(`${API_BASE}/reports/export/csv`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ report_ids: reportIds }),
  })
  if (!res.ok) throw new Error(`CSV export failed (${res.status})`)
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = 'advisor_comparison_matrix.csv'
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}
