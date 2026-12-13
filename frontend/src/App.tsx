import { useCallback, useRef, useState } from 'react'
import ForecastControl from './components/ForecastControl'
import RouteList from './components/RouteList'
import TripForm from './components/TripForm'
import TripMap from './components/TripMap'
import { fetchHeatmap, fetchPlan } from './lib/api'
import { fmtDateTime } from './lib/format'
import type { Heatmap, Plan, TripInput } from './lib/types'

export default function App() {
  const [plan, setPlan] = useState<Plan | null>(null)
  const [heatmap, setHeatmap] = useState<Heatmap | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [interval, setCheckpointInterval] = useState<TripInput['interval_miles']>(25)
  const [hour, setHour] = useState(0)
  const [showHeatmap, setShowHeatmap] = useState(true)
  const [loading, setLoading] = useState(false)
  const [heatLoading, setHeatLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [heatError, setHeatError] = useState<string | null>(null)
  const lastInput = useRef<TripInput | null>(null)
  const inflight = useRef<AbortController | null>(null)

  const run = useCallback(async (input: TripInput, withHeatmap: boolean) => {
    inflight.current?.abort()
    const ctrl = new AbortController()
    inflight.current = ctrl
    lastInput.current = input
    setLoading(true)
    setError(null)
    try {
      const p = await fetchPlan(input, ctrl.signal)
      setPlan(p)
      setSelectedId(p.recommended_route_id)
    } catch (e) {
      if (!ctrl.signal.aborted) setError((e as Error).message)
      return
    } finally {
      if (!ctrl.signal.aborted) setLoading(false)
    }

    // The heatmap does not depend on the checkpoint interval, so keep it when only that changes.
    if (!withHeatmap) return
    setHeatmap(null)
    setHour(0)
    setHeatLoading(true)
    setHeatError(null)
    try {
      setHeatmap(await fetchHeatmap(input, ctrl.signal))
    } catch (e) {
      if (!ctrl.signal.aborted) setHeatError((e as Error).message)
    } finally {
      if (!ctrl.signal.aborted) setHeatLoading(false)
    }
  }, [])

  const changeInterval = (v: TripInput['interval_miles']) => {
    setCheckpointInterval(v)
    if (lastInput.current && !loading) run({ ...lastInput.current, interval_miles: v }, false)
  }

  return (
    <div className="app">
      <aside className="sidebar">
        <header>
          <h1>Weather-Aware Truck Routing</h1>
          <p>Compares three routes using the forecast at the time the truck reaches each point.</p>
        </header>
        <TripForm loading={loading} interval={interval} onIntervalChange={changeInterval} onSubmit={(i) => run(i, true)} />
        {error && <div className="error">{error}</div>}
        {plan && (
          <div className="trip-meta">
            {plan.origin.name} → {plan.destination.name}
            <br />
            Departs {fmtDateTime(plan.departure)} · {plan.load_lb.toLocaleString()} lb
          </div>
        )}
        {plan && <RouteList plan={plan} selectedId={selectedId} onSelect={setSelectedId} />}
        {!plan && !loading && !error && <p className="empty">Enter a trip and press “Find safest route”. Routes, checkpoints and the forecast heatmap appear on the map.</p>}
        <footer>
          Routing © OSRM / OpenStreetMap · Forecasts © Open-Meteo · Geocoding © Nominatim
        </footer>
      </aside>
      <main className="map-wrap">
        <TripMap plan={plan} heatmap={heatmap} showHeatmap={showHeatmap} hour={hour} selectedId={selectedId} onSelect={setSelectedId} />
        {loading && <div className="map-loading">Checking routes and weather…</div>}
        {(plan || heatLoading) && (
          <ForecastControl
            heatmap={heatmap}
            loading={heatLoading}
            error={heatError}
            hour={hour}
            onHour={setHour}
            visible={showHeatmap}
            onVisible={setShowHeatmap}
          />
        )}
      </main>
    </div>
  )
}
