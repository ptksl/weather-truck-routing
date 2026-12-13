export type RiskKey = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel'

export interface TripInput {
  origin: string
  destination: string
  departure: string // ISO 8601 with offset
  load_lb: number
  interval_miles: 10 | 25 | 50
}

export interface Checkpoint {
  mile: number
  lat: number
  lon: number
  eta: string
  wind_mph: number
  rain_in_hr: number
  snow_in_hr: number
  forecast_available: boolean
  level: RiskKey
  level_label: string
  reasons: string[]
  covers_miles: number
}

export interface RouteSummary {
  miles_by_level: Record<RiskKey, number>
  avg_risk: number
  max_level: RiskKey
  max_level_label: string
}

export interface RouteOption {
  id: string
  name: string
  roads: string
  distance_miles: number
  duration_hours: number
  arrival: string
  geometry: [number, number][]
  checkpoints: Checkpoint[]
  summary: RouteSummary
  recommended: boolean
  rank: number
}

export interface Place {
  name: string
  lat: number
  lon: number
}

export interface Plan {
  origin: Place
  destination: Place
  departure: string
  load_lb: number
  interval_miles: number
  routes: RouteOption[]
  recommended_route_id: string
  recommendation_reason: string
}

export interface Heatmap {
  start: string
  hours: string[]
  points: [number, number][]
  cell_miles: number
  frames: (number | null)[][] // frames[hour][point] -> risk score 0..4
}
