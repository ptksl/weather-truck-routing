import { useEffect, useState } from 'react'
import { fmtDateTime } from '../lib/format'
import { RISK_LEVELS } from '../lib/risk'
import type { Heatmap } from '../lib/types'

interface Props {
  heatmap: Heatmap | null
  loading: boolean
  error: string | null
  hour: number
  onHour: (h: number) => void
  visible: boolean
  onVisible: (v: boolean) => void
}

export default function ForecastControl({ heatmap, loading, error, hour, onHour, visible, onVisible }: Props) {
  const [playing, setPlaying] = useState(false)
  const max = heatmap ? heatmap.hours.length - 1 : 48

  useEffect(() => {
    if (!playing) return
    const id = window.setInterval(() => onHour((hour + 1) % (max + 1)), 350)
    return () => window.clearInterval(id)
  }, [playing, hour, max, onHour])

  return (
    <div className="forecast">
      <div className="forecast-top">
        <label className="toggle">
          <input type="checkbox" checked={visible} onChange={(e) => onVisible(e.target.checked)} />
          Weather risk heatmap
        </label>
        <span className="forecast-time">
          {loading && 'Loading forecast…'}
          {error && <span className="error-inline">{error}</span>}
          {heatmap && !loading && (
            <>
              <b>+{hour} h</b> · {fmtDateTime(heatmap.hours[hour])}
            </>
          )}
        </span>
      </div>
      <div className="forecast-slider">
        <button type="button" className="play" onClick={() => setPlaying((p) => !p)} disabled={!heatmap} aria-label={playing ? 'Pause' : 'Play'}>
          {playing ? '❚❚' : '▶'}
        </button>
        <input
          type="range"
          min={0}
          max={max}
          value={hour}
          disabled={!heatmap}
          onChange={(e) => {
            setPlaying(false)
            onHour(Number(e.target.value))
          }}
          aria-label="Forecast hour after departure"
        />
      </div>
      <div className="legend">
        {RISK_LEVELS.map((l) => (
          <span key={l.key}>
            <i style={{ background: l.color }} />
            {l.label}
          </span>
        ))}
        <span className="legend-note">● truck position at this hour</span>
      </div>
    </div>
  )
}
