import type { Alert, AlertDetail, Alias, Candidate, Disclosure, Overview } from './types'

const ROOT = '/api'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(ROOT + path, init)
  } catch {
    throw new Error('The local data service is not running. Start it with the command in the project README.')
  }
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(body.detail || 'The request could not be completed.')
  return body as T
}

const json = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const api = {
  overview: () => request<Overview>('/overview'),
  alerts: (query = '', offset = 0, limit = 25) => request<{ total: number; records: Alert[] }>(
    `/alerts?query=${encodeURIComponent(query)}&offset=${offset}&limit=${limit}`,
  ),
  alert: (key: string) => request<AlertDetail>(`/alert-detail?company_key=${encodeURIComponent(key)}`),
  disclosures: (params: URLSearchParams) => request<{ total: number; records: Disclosure[] }>(`/disclosures?${params}`),
  companies: (query = '') => request<{ total: number; records: Alias[]; companies: { company_key: string; display_name: string }[] }>(
    `/companies?query=${encodeURIComponent(query)}&limit=100`,
  ),
  matches: () => request<{ records: Candidate[] }>('/matches?limit=100'),
  reviewMatch: (pair_key: string, approve: boolean) => request('/matches/review', json({ pair_key, approve })),
  linkCompany: (data: { source: string; source_code: string; target_company_key: string; display_name?: string }) => request('/companies/link', json(data)),
  imports: () => request<{ records: Record<string, unknown>[] }>('/imports'),
  upload: (path: string, file: File) => request<Record<string, unknown>>(path, {
    method: 'POST',
    headers: { 'X-Filename': file.name, 'Content-Type': 'text/csv' },
    body: file,
  }),
  syncDalalOS: (days: number) => request<Record<string, unknown>>('/sync/dalalos', json({ days })),
  recent: () => request<{ total: number; records: Disclosure[] }>('/recent-disclosures?limit=8'),
}
