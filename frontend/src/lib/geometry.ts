import type { Checkpoint, RiskKey } from './types'

type LL = [number, number]

export function haversineMiles(a: LL, b: LL): number {
  const R = 3958.8
  const toRad = (d: number) => (d * Math.PI) / 180
  const dLat = toRad(b[0] - a[0])
  const dLon = toRad(b[1] - a[1])
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(a[0])) * Math.cos(toRad(b[0])) * Math.sin(dLon / 2) ** 2
  return 2 * R * Math.asin(Math.sqrt(h))
}

/** Cumulative miles at every vertex, scaled so the last value equals the route's official length. */
export function cumulativeMiles(coords: LL[], totalMiles: number): number[] {
  const cum = [0]
  for (let i = 1; i < coords.length; i++) cum.push(cum[i - 1] + haversineMiles(coords[i - 1], coords[i]))
  const scale = cum[cum.length - 1] > 0 ? totalMiles / cum[cum.length - 1] : 1
  return cum.map((m) => m * scale)
}

/**
 * Split a route into runs of the same risk level. Each checkpoint owns the stretch half-way to its
 * neighbours (the same rule the backend uses to count miles per level).
 */
export function riskSegments(coords: LL[], cum: number[], checkpoints: Checkpoint[]): { level: RiskKey; coords: LL[] }[] {
  if (!checkpoints.length) return []
  const bounds = checkpoints.map((cp, i) => (i + 1 < checkpoints.length ? (cp.mile + checkpoints[i + 1].mile) / 2 : Infinity))
  const out: { level: RiskKey; coords: LL[] }[] = []
  let k = 0
  for (let i = 1; i < coords.length; i++) {
    const mid = (cum[i - 1] + cum[i]) / 2
    while (mid > bounds[k]) k++
    const level = checkpoints[k].level
    const last = out[out.length - 1]
    if (last && last.level === level) last.coords.push(coords[i])
    else out.push({ level, coords: [coords[i - 1], coords[i]] })
  }
  return out
}

/** Where the truck is at `time` (ms), interpolating between checkpoint ETAs along the route. */
export function positionAt(coords: LL[], cum: number[], checkpoints: Checkpoint[], time: number): LL | null {
  const etas = checkpoints.map((c) => Date.parse(c.eta))
  if (!checkpoints.length || time < etas[0] || time > etas[etas.length - 1]) return null
  let i = 1
  while (i < etas.length - 1 && etas[i] < time) i++
  const t = etas[i] === etas[i - 1] ? 0 : (time - etas[i - 1]) / (etas[i] - etas[i - 1])
  const mile = checkpoints[i - 1].mile + (checkpoints[i].mile - checkpoints[i - 1].mile) * Math.min(1, Math.max(0, t))
  let j = 1
  while (j < cum.length - 1 && cum[j] < mile) j++
  const f = cum[j] === cum[j - 1] ? 0 : (mile - cum[j - 1]) / (cum[j] - cum[j - 1])
  return [coords[j - 1][0] + (coords[j][0] - coords[j - 1][0]) * f, coords[j - 1][1] + (coords[j][1] - coords[j - 1][1]) * f]
}
