import type { Heatmap, Plan, TripInput } from './types'

async function post<T>(path: string, body: TripInput, signal?: AbortSignal): Promise<T> {
  const res = await fetch(`/api/${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(errorMessage(data, res.status))
  return data as T
}

function errorMessage(data: unknown, status: number): string {
  if (data && typeof data === 'object') {
    const d = data as Record<string, unknown>
    if (typeof d.detail === 'string') return d.detail
    // DRF validation errors: { field: ["message"] }
    const first = Object.entries(d)[0]
    if (first) {
      const [field, msgs] = first
      const msg = Array.isArray(msgs) ? msgs[0] : String(msgs)
      return field === 'non_field_errors' ? String(msg) : `${field.replace('_', ' ')}: ${msg}`
    }
  }
  return `Request failed (${status})`
}

export const fetchPlan = (input: TripInput, signal?: AbortSignal) => post<Plan>('plan', input, signal)
export const fetchHeatmap = (input: TripInput, signal?: AbortSignal) => post<Heatmap>('heatmap', input, signal)
