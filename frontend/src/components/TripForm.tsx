import { useState, type FormEvent } from 'react'
import { toLocalInput } from '../lib/format'
import type { TripInput } from '../lib/types'

const INTERVALS = [10, 25, 50] as const

const EXAMPLES = [
  { origin: 'Chicago, IL', destination: 'Denver, CO' },
  { origin: 'Seattle, WA', destination: 'Salt Lake City, UT' },
  { origin: 'Dallas, TX', destination: 'Atlanta, GA' },
]

function nextHour(): Date {
  const d = new Date()
  d.setHours(d.getHours() + 1, 0, 0, 0)
  return d
}

interface Props {
  loading: boolean
  interval: TripInput['interval_miles']
  onIntervalChange: (v: TripInput['interval_miles']) => void
  onSubmit: (input: TripInput) => void
}

export default function TripForm({ loading, interval, onIntervalChange, onSubmit }: Props) {
  const [origin, setOrigin] = useState(EXAMPLES[0].origin)
  const [destination, setDestination] = useState(EXAMPLES[0].destination)
  const [departure, setDeparture] = useState(toLocalInput(nextHour()))
  const [load, setLoad] = useState('35000')

  const submit = (e: FormEvent) => {
    e.preventDefault()
    onSubmit({
      origin,
      destination,
      departure: new Date(departure).toISOString(),
      load_lb: Number(load),
      interval_miles: interval,
    })
  }

  return (
    <form className="trip-form" onSubmit={submit}>
      <label>
        <span>Origin</span>
        <input value={origin} onChange={(e) => setOrigin(e.target.value)} placeholder="City, state or lat, lon" required />
      </label>
      <label>
        <span>Destination</span>
        <input value={destination} onChange={(e) => setDestination(e.target.value)} placeholder="City, state or lat, lon" required />
      </label>
      <div className="examples">
        {EXAMPLES.map((ex) => (
          <button
            type="button"
            key={ex.origin}
            onClick={() => {
              setOrigin(ex.origin)
              setDestination(ex.destination)
            }}
          >
            {ex.origin.split(',')[0]} → {ex.destination.split(',')[0]}
          </button>
        ))}
      </div>
      <div className="row">
        <label>
          <span>Departure</span>
          <input type="datetime-local" value={departure} onChange={(e) => setDeparture(e.target.value)} required />
        </label>
        <label className="load">
          <span>Load (lb)</span>
          <input type="number" min={0} max={200000} step={500} value={load} onChange={(e) => setLoad(e.target.value)} required />
        </label>
      </div>
      <div className="interval">
        <span>Weather checkpoint every</span>
        <div className="segmented" role="radiogroup" aria-label="Checkpoint interval">
          {INTERVALS.map((v) => (
            <button type="button" key={v} role="radio" aria-checked={interval === v} className={interval === v ? 'on' : ''} onClick={() => onIntervalChange(v)}>
              {v} mi
            </button>
          ))}
        </div>
      </div>
      <button className="primary" type="submit" disabled={loading}>
        {loading ? 'Checking routes and weather…' : 'Find safest route'}
      </button>
    </form>
  )
}
