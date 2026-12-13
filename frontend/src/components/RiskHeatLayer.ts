import L from 'leaflet'
import { scoreRgb } from '../lib/risk'

const OPACITY = 0.55

/**
 * A canvas overlay that paints each corridor grid point as a soft disc coloured by its risk score.
 *
 * Changing the forecast hour only swaps the value array and repaints one canvas (a few hundred
 * gradient fills), so scrubbing the slider stays smooth. Discs are drawn opaque on an offscreen
 * canvas and composited once at a fixed opacity, so overlapping discs don't build up into
 * misleadingly "hotter" areas.
 */
export class RiskHeatLayer extends L.Layer {
  private canvas: HTMLCanvasElement | null = null
  private buffer = document.createElement('canvas')
  private points: L.LatLng[] = []
  private values: (number | null)[] = []
  private cellMiles = 10
  private frame = 0

  setData(points: [number, number][], cellMiles: number) {
    this.points = points.map(([lat, lon]) => L.latLng(lat, lon))
    this.cellMiles = cellMiles
    this.scheduleRedraw()
  }

  setValues(values: (number | null)[]) {
    this.values = values
    this.scheduleRedraw()
  }

  onAdd(map: L.Map) {
    this.canvas = L.DomUtil.create('canvas', 'risk-heat leaflet-zoom-hide')
    map.getPanes().overlayPane.appendChild(this.canvas)
    map.on('moveend zoomend resize', this.scheduleRedraw, this)
    this.scheduleRedraw()
    return this
  }

  onRemove(map: L.Map) {
    map.off('moveend zoomend resize', this.scheduleRedraw, this)
    cancelAnimationFrame(this.frame)
    this.canvas?.remove()
    this.canvas = null
    return this
  }

  private scheduleRedraw() {
    cancelAnimationFrame(this.frame)
    this.frame = requestAnimationFrame(() => this.redraw())
  }

  private redraw() {
    const map = this._map
    const canvas = this.canvas
    if (!map || !canvas) return
    const size = map.getSize()
    const dpr = window.devicePixelRatio || 1
    for (const c of [canvas, this.buffer]) {
      c.width = size.x * dpr
      c.height = size.y * dpr
    }
    canvas.style.width = `${size.x}px`
    canvas.style.height = `${size.y}px`
    L.DomUtil.setPosition(canvas, map.containerPointToLayerPoint([0, 0]))

    // Disc radius covers about one grid cell at the current zoom so the corridor looks continuous.
    const center = map.getCenter()
    const metersPerPixel = (40075016.686 * Math.cos((center.lat * Math.PI) / 180)) / 2 ** (map.getZoom() + 8)
    const radius = Math.max(6, (this.cellMiles * 1609.344 * 1.15) / metersPerPixel)

    const buf = this.buffer.getContext('2d')!
    buf.setTransform(dpr, 0, 0, dpr, 0, 0)
    buf.clearRect(0, 0, size.x, size.y)
    for (let i = 0; i < this.points.length; i++) {
      const v = this.values[i]
      if (v == null) continue
      const p = map.latLngToContainerPoint(this.points[i])
      if (p.x < -radius || p.y < -radius || p.x > size.x + radius || p.y > size.y + radius) continue
      const [r, g, b] = scoreRgb(v)
      const grad = buf.createRadialGradient(p.x, p.y, 0, p.x, p.y, radius)
      grad.addColorStop(0, `rgba(${r},${g},${b},1)`)
      grad.addColorStop(0.5, `rgba(${r},${g},${b},0.8)`)
      grad.addColorStop(1, `rgba(${r},${g},${b},0)`)
      buf.fillStyle = grad
      buf.fillRect(p.x - radius, p.y - radius, radius * 2, radius * 2)
    }

    const ctx = canvas.getContext('2d')!
    ctx.clearRect(0, 0, canvas.width, canvas.height)
    ctx.globalAlpha = OPACITY
    ctx.drawImage(this.buffer, 0, 0)
  }
}
