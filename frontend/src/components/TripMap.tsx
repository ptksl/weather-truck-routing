import L from 'leaflet'
import { useEffect, useMemo, useRef } from 'react'
import { CircleMarker, MapContainer, Marker, Pane, Polyline, TileLayer, Tooltip, useMap } from 'react-leaflet'
import { fmtDuration, fmtMiles, fmtTime } from '../lib/format'
import { cumulativeMiles, haversineMiles, positionAt, riskSegments } from '../lib/geometry'
import { riskColor } from '../lib/risk'
import type { Heatmap, Plan, RouteOption } from '../lib/types'
import { RiskHeatLayer } from './RiskHeatLayer'

interface Props {
  plan: Plan | null
  heatmap: Heatmap | null
  showHeatmap: boolean
  hour: number
  selectedId: string | null
  onSelect: (id: string) => void
}

const US_CENTER: [number, number] = [39.5, -98.35]

const truckIcon = L.divIcon({
  className: 'truck-marker',
  html: '<div class="truck-dot" title="Truck position at this forecast hour"></div>',
  iconSize: [22, 22],
  iconAnchor: [11, 11],
})

export default function TripMap({ plan, heatmap, showHeatmap, hour, selectedId, onSelect }: Props) {
  const routes = plan?.routes ?? []
  const selected = routes.find((r) => r.id === selectedId) ?? null
  const others = routes.filter((r) => r.id !== selectedId)
  const badgeSpots = useMemo(() => badgePositions(plan?.routes ?? []), [plan])

  return (
    <MapContainer center={US_CENTER} zoom={4} preferCanvas className="map" zoomControl={false}>
      <TileLayer
        attribution="Tiles &copy; Esri &mdash; Esri, HERE, Garmin, &copy; OpenStreetMap contributors"
        url="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"
        maxZoom={16}
      />
      <TileLayer
        url="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}"
        maxZoom={16}
        pane="shadowPane"
      />
      <ZoomControlRight />
      {plan && <FitToPlan plan={plan} />}
      <HeatLayer heatmap={heatmap} visible={showHeatmap} hour={hour} />

      {others.map((r) => (
        <Polyline
          key={`alt-${r.id}`}
          positions={r.geometry}
          pathOptions={{ color: '#5b6b78', weight: 5, opacity: 0.55, dashArray: '2 8', lineCap: 'round' }}
          eventHandlers={{ click: () => onSelect(r.id) }}
        >
          <Tooltip sticky>{routeLabel(r)} · click to select</Tooltip>
        </Polyline>
      ))}
      {selected && <SelectedRoute route={selected} />}

      <Pane name="checkpoints" style={{ zIndex: 550 }}>
        {others.flatMap((r) =>
          r.checkpoints.map((cp, i) => (
            <CircleMarker
              key={`${r.id}-${i}`}
              center={[cp.lat, cp.lon]}
              radius={3.5}
              pathOptions={{ color: '#fff', weight: 1, fillColor: riskColor(cp.level), fillOpacity: 0.8 }}
              eventHandlers={{ click: () => onSelect(r.id) }}
            >
              <Tooltip>{checkpointText(r, cp)}</Tooltip>
            </CircleMarker>
          )),
        )}
        {selected?.checkpoints.map((cp, i) => (
          <CircleMarker
            key={`${selected.id}-sel-${i}`}
            center={[cp.lat, cp.lon]}
            radius={6}
            pathOptions={{ color: '#fff', weight: 2, fillColor: riskColor(cp.level), fillOpacity: 1 }}
          >
            <Tooltip>{checkpointText(selected, cp)}</Tooltip>
          </CircleMarker>
        ))}
        {routes.map((r) => (
          <RouteBadge key={`badge-${r.id}`} route={r} position={badgeSpots[r.id]} active={r.id === selectedId} onSelect={onSelect} />
        ))}
      </Pane>

      {selected && heatmap && <TruckAtHour route={selected} time={Date.parse(heatmap.hours[hour])} />}
      {plan && (
        <>
          <CircleMarker center={[plan.origin.lat, plan.origin.lon]} radius={8} pathOptions={{ color: '#fff', weight: 3, fillColor: '#0f3d4c', fillOpacity: 1 }}>
            <Tooltip direction="top">Start: {plan.origin.name}</Tooltip>
          </CircleMarker>
          <CircleMarker center={[plan.destination.lat, plan.destination.lon]} radius={8} pathOptions={{ color: '#0f3d4c', weight: 3, fillColor: '#fff', fillOpacity: 1 }}>
            <Tooltip direction="top">Destination: {plan.destination.name}</Tooltip>
          </CircleMarker>
        </>
      )}
    </MapContainer>
  )
}

const routeLabel = (r: RouteOption) => `${r.name}${r.recommended ? ' (recommended)' : ''}: ${fmtMiles(r.distance_miles)}, ${fmtDuration(r.duration_hours)}`

function checkpointText(r: RouteOption, cp: RouteOption['checkpoints'][number]) {
  return (
    <div className="cp-tip">
      <strong>{r.name} · mile {Math.round(cp.mile)}</strong>
      <div>ETA {fmtTime(cp.eta)}</div>
      <div>
        Wind {cp.wind_mph} mph · Rain {cp.rain_in_hr} in/hr · Snow {cp.snow_in_hr} in/hr
      </div>
      <div>
        Risk: <b style={{ color: riskColor(cp.level) }}>{cp.level_label}</b>
        {cp.reasons.length > 0 && ` (${cp.reasons.join(', ')})`}
        {!cp.forecast_available && ' · no forecast for this hour'}
      </div>
    </div>
  )
}

function SelectedRoute({ route }: { route: RouteOption }) {
  const segments = useMemo(() => {
    const cum = cumulativeMiles(route.geometry, route.distance_miles)
    return riskSegments(route.geometry, cum, route.checkpoints)
  }, [route])
  return (
    <>
      <Polyline positions={route.geometry} pathOptions={{ color: '#0f3d4c', weight: 10, opacity: 0.9, lineCap: 'round' }} />
      {segments.map((s, i) => (
        <Polyline key={i} positions={s.coords} pathOptions={{ color: riskColor(s.level), weight: 5, opacity: 1, lineCap: 'round' }} />
      ))}
    </>
  )
}

/**
 * Where to pin each route's summary label: the point in the middle 60% of the route that is farthest
 * from the other routes and from labels already placed, so labels sit where the routes diverge.
 */
function badgePositions(routes: RouteOption[]): Record<string, [number, number]> {
  const sample = (r: RouteOption, n: number) => Array.from({ length: n }, (_, i) => r.geometry[Math.floor((r.geometry.length - 1) * (i / (n - 1)))])
  const out: Record<string, [number, number]> = {}
  const placed: [number, number][] = []
  for (const r of routes) {
    const obstacles = [...routes.filter((o) => o.id !== r.id).flatMap((o) => sample(o, 80)), ...placed]
    let best = r.geometry[Math.floor(r.geometry.length / 2)]
    let bestScore = -1
    for (const p of sample(r, 41).slice(8, 33)) {
      const score = obstacles.length ? Math.min(...obstacles.map((o) => haversineMiles(p, o))) : 0
      if (score > bestScore) {
        bestScore = score
        best = p
      }
    }
    out[r.id] = best
    placed.push(best)
  }
  return out
}

/** A permanent label on each route carrying its summary. */
function RouteBadge({ route, position, active, onSelect }: { route: RouteOption; position: [number, number]; active: boolean; onSelect: (id: string) => void }) {
  const mid = position
  const icon = useMemo(
    () =>
      L.divIcon({
        className: '',
        html: `<div class="route-badge ${active ? 'active' : ''}"><b>${route.id}</b>${route.recommended ? '<span>★</span>' : ''}<em>${fmtDuration(route.duration_hours)} · ${route.summary.max_level_label}</em></div>`,
        iconSize: undefined,
        iconAnchor: [0, 0],
      }),
    [route, active],
  )
  return <Marker position={mid} icon={icon} eventHandlers={{ click: () => onSelect(route.id) }} />
}

function TruckAtHour({ route, time }: { route: RouteOption; time: number }) {
  const cum = useMemo(() => cumulativeMiles(route.geometry, route.distance_miles), [route])
  const pos = positionAt(route.geometry, cum, route.checkpoints, time)
  if (!pos) return null
  return <Marker position={pos} icon={truckIcon} interactive={false} />
}

function HeatLayer({ heatmap, visible, hour }: { heatmap: Heatmap | null; visible: boolean; hour: number }) {
  const map = useMap()
  const layer = useRef<RiskHeatLayer | null>(null)

  useEffect(() => {
    layer.current = new RiskHeatLayer()
    return () => {
      layer.current?.remove()
      layer.current = null
    }
  }, [])

  useEffect(() => {
    const l = layer.current
    if (!l) return
    if (heatmap && visible) {
      if (!map.hasLayer(l)) l.addTo(map)
    } else if (map.hasLayer(l)) {
      l.remove()
    }
  }, [map, heatmap, visible])

  useEffect(() => {
    if (heatmap) layer.current?.setData(heatmap.points, heatmap.cell_miles)
  }, [heatmap])

  useEffect(() => {
    if (heatmap) layer.current?.setValues(heatmap.frames[Math.min(hour, heatmap.frames.length - 1)])
  }, [heatmap, hour])

  return null
}

function FitToPlan({ plan }: { plan: Plan }) {
  const map = useMap()
  useEffect(() => {
    const bounds = L.latLngBounds(plan.routes.flatMap((r) => r.geometry))
    map.flyToBounds(bounds, { padding: [60, 60], duration: 0.8 })
  }, [map, plan])
  return null
}

function ZoomControlRight() {
  const map = useMap()
  useEffect(() => {
    const zc = L.control.zoom({ position: 'topright' }).addTo(map)
    return () => {
      zc.remove()
    }
  }, [map])
  return null
}
