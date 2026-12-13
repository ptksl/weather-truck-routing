import { fmtDateTime, fmtDuration, fmtMiles, fmtTime } from '../lib/format'
import { RISK_LEVELS, riskColor } from '../lib/risk'
import type { Plan, RouteOption } from '../lib/types'

interface Props {
  plan: Plan
  selectedId: string | null
  onSelect: (id: string) => void
}

export default function RouteList({ plan, selectedId, onSelect }: Props) {
  const routes = [...plan.routes].sort((a, b) => a.rank - b.rank)
  return (
    <div className="routes">
      <p className="reason">{plan.recommendation_reason}</p>
      {routes.map((r) => (
        <RouteCard key={r.id} route={r} selected={r.id === selectedId} onSelect={() => onSelect(r.id)} />
      ))}
      {selectedId && <CheckpointTable route={plan.routes.find((r) => r.id === selectedId)!} />}
    </div>
  )
}

function RouteCard({ route, selected, onSelect }: { route: RouteOption; selected: boolean; onSelect: () => void }) {
  const s = route.summary
  return (
    <button type="button" className={`route-card ${selected ? 'selected' : ''}`} onClick={onSelect} aria-pressed={selected}>
      <div className="card-head">
        <span className="route-id">{route.id}</span>
        <div className="card-title">
          <strong>{route.name}</strong>
          <small title={route.roads}>{route.roads || 'Local roads'}</small>
        </div>
        {route.recommended && <span className="badge">Recommended</span>}
      </div>
      <div className="stats">
        <div><small>Distance</small>{fmtMiles(route.distance_miles)}</div>
        <div><small>Drive time</small>{fmtDuration(route.duration_hours)}</div>
        <div><small>Arrives</small>{fmtTime(route.arrival)}</div>
        <div><small>Worst</small><span style={{ color: riskColor(s.max_level) }}>{s.max_level_label}</span></div>
      </div>
      <RiskBar route={route} />
      <div className="levels">
        {RISK_LEVELS.filter((l) => s.miles_by_level[l.key] > 0).map((l) => (
          <span key={l.key}>
            <i style={{ background: l.color }} />
            {l.label} {fmtMiles(s.miles_by_level[l.key])}
          </span>
        ))}
        <span className="avg">Avg risk {s.avg_risk.toFixed(2)} / 4</span>
      </div>
    </button>
  )
}

function RiskBar({ route }: { route: RouteOption }) {
  // Checkpoints in order, each as wide as the miles it represents, so the bar reads like the road.
  return (
    <div className="risk-bar" aria-label="Risk along the route">
      {route.checkpoints.map((cp, i) => (
        <span key={i} style={{ flexGrow: cp.covers_miles, background: riskColor(cp.level) }} title={`Mile ${Math.round(cp.mile)}: ${cp.level_label}`} />
      ))}
    </div>
  )
}

function CheckpointTable({ route }: { route: RouteOption }) {
  return (
    <details className="cp-table">
      <summary>{route.name} checkpoints ({route.checkpoints.length})</summary>
      <table>
        <thead>
          <tr><th>Mile</th><th>ETA</th><th>Wind</th><th>Rain</th><th>Snow</th><th>Risk</th></tr>
        </thead>
        <tbody>
          {route.checkpoints.map((cp, i) => (
            <tr key={i}>
              <td>{Math.round(cp.mile)}</td>
              <td title={fmtDateTime(cp.eta)}>{fmtTime(cp.eta)}</td>
              <td>{cp.wind_mph}</td>
              <td>{cp.rain_in_hr}</td>
              <td>{cp.snow_in_hr}</td>
              <td><span className="pill" style={{ background: riskColor(cp.level) }}>{cp.level_label}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="units">Wind in mph, rain and snow in in/hr, forecast for the hour the truck reaches each point.</p>
    </details>
  )
}
