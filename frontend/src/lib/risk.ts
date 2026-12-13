import type { RiskKey } from './types'

export const RISK_LEVELS: { key: RiskKey; label: string; color: string }[] = [
  { key: 'low', label: 'Low', color: '#2f9e5b' },
  { key: 'moderate', label: 'Moderate', color: '#e3b505' },
  { key: 'high', label: 'High', color: '#f07b1d' },
  { key: 'severe', label: 'Severe', color: '#d63a2f' },
  { key: 'no_travel', label: 'No Travel', color: '#7a1fa2' },
]

export const riskColor = (key: RiskKey) => RISK_LEVELS.find((l) => l.key === key)!.color

const RGB = RISK_LEVELS.map((l) => {
  const n = parseInt(l.color.slice(1), 16)
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
})

/** Colour for a continuous 0-4 score, blending between the level colours. */
export function scoreRgb(score: number): [number, number, number] {
  const s = Math.min(4, Math.max(0, score))
  const i = Math.min(3, Math.floor(s))
  const t = s - i
  const a = RGB[i]
  const b = RGB[i + 1]
  return [0, 1, 2].map((k) => Math.round(a[k] + (b[k] - a[k]) * t)) as [number, number, number]
}
