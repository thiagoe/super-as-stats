export const RANGE_HOURS: Record<string, number> = { '24h': 24, '7d': 168, '30d': 720, '90d': 2160 }
export const RANGE_LABELS: Record<string, string> = { '24h': '24h', '7d': '7d', '30d': '30d', '90d': '90d' }
export const RANGE_WINDOW_LABEL: Record<string, string> = { '24h': 'últimas 24 horas', '7d': 'últimos 7 dias', '30d': 'últimos 30 dias', '90d': 'últimos 90 dias' }

/** Escape text before interpolating it into SVG/HTML strings rendered via v-html. */
export function esc(s: string | null | undefined): string {
  return String(s ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

/**
 * Parse a timestamp from the API. ClickHouse bucket times come back as naive
 * UTC ("2026-12-18T16:20:00", no zone); JS would read those as *local* time and
 * shift every chart by the UTC offset. Naive strings are therefore taken as UTC.
 */
export function parseApiTime(s: string): Date {
  return new Date(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(s) ? s : s + 'Z')
}

export function rangeParams(range: string): { from: string; to: string } {
  const to = new Date()
  const from = new Date(to.getTime() - RANGE_HOURS[range] * 3_600_000)
  return { from: from.toISOString(), to: to.toISOString() }
}

export function fmt(bytes: number): string {
  if (bytes >= 1e12) return (bytes / 1e12).toFixed(2) + ' TB'
  if (bytes >= 1e9)  return (bytes / 1e9).toFixed(2)  + ' GB'
  if (bytes >= 1e6)  return (bytes / 1e6).toFixed(2)  + ' MB'
  if (bytes >= 1e3)  return (bytes / 1e3).toFixed(0)  + ' KB'
  return bytes + ' B'
}

/** Three significant digits: 569 Mbps, 16.7 Gbps, 1.14 Gbps. Keeps axis labels narrow. */
function sig3(v: number): string {
  if (v >= 100) return v.toFixed(0)
  if (v >= 10) return v.toFixed(1)
  return v.toFixed(2)
}

export function fmtBps(bps: number): string {
  if (bps >= 1e12) return sig3(bps / 1e12) + ' Tbps'
  if (bps >= 1e9)  return sig3(bps / 1e9)  + ' Gbps'
  if (bps >= 1e6)  return sig3(bps / 1e6)  + ' Mbps'
  if (bps >= 1e3)  return sig3(bps / 1e3)  + ' Kbps'
  return bps.toFixed(0) + ' bps'
}

export function hexToRgba(hex: string, alpha: number): string {
  const h = hex.replace('#', '').padEnd(6, '0')
  const r = parseInt(h.slice(0, 2), 16)
  const g = parseInt(h.slice(2, 4), 16)
  const b = parseInt(h.slice(4, 6), 16)
  return `rgba(${r},${g},${b},${alpha})`
}

/** Normalises '#abc123' / 'abc123' to '#abc123'. */
export function cssColor(hex: string): string {
  return '#' + hex.replace('#', '')
}

export function countryFlag(code: string | null): string {
  if (!code || code.length !== 2) return ''
  return code.toUpperCase().split('').map(c => String.fromCodePoint(127397 + c.charCodeAt(0))).join('')
}

// ── chart model ──────────────────────────────────────────────────────────────

export interface ChartBucket {
  bucket_start: string
  bytes_v4_in: number
  bytes_v4_out: number
  bytes_v6_in: number
  bytes_v6_out: number
}

/** One stacked layer: a link (Top AS / Ver AS) or an AS (Uso do link). */
export interface ChartSeries {
  key: string | number
  label: string
  color: string // hex, with or without '#'
  buckets: ChartBucket[]
}

export interface ChartModel {
  timestamps: number[]
  /** ins[s][i] / outs[s][i]: bps of series s at timestamps[i] */
  ins: number[][]
  outs: number[][]
  totalIn: number[]
  totalOut: number[]
  maxVal: number
  hasSeries: boolean
  hasTraffic: boolean
  p95In: number
  p95Out: number
}

export function buildChartModel(
  series: ChartSeries[],
  mode: 'ipv4' | 'ipv6',
  bSecs: number,
  fromTs?: Date,
  toTs?: Date,
): ChartModel {
  const maps = series.map(s => {
    const inMap = new Map<number, number>()
    const outMap = new Map<number, number>()
    for (const b of s.buckets) {
      const t = parseApiTime(b.bucket_start).getTime()
      const rawIn  = mode === 'ipv4' ? b.bytes_v4_in  : b.bytes_v6_in
      const rawOut = mode === 'ipv4' ? b.bytes_v4_out : b.bytes_v6_out
      inMap.set(t, (inMap.get(t) ?? 0) + rawIn * 8 / bSecs)
      outMap.set(t, (outMap.get(t) ?? 0) + rawOut * 8 / bSecs)
    }
    return { inMap, outMap }
  })

  // Full zero-filled grid from the first data point (minus one bucket) to the
  // end of the requested range, so sparse data renders as area, not columns.
  const tsFromData = new Set<number>()
  for (const { inMap } of maps) for (const t of inMap.keys()) tsFromData.add(t)
  let timestamps: number[]
  if (fromTs && toTs) {
    const stepMs = bSecs * 1000
    const fromAligned = Math.ceil(fromTs.getTime() / stepMs) * stepMs
    let firstDataTs = Infinity
    for (const t of tsFromData) if (t < firstDataTs) firstDataTs = t
    if (firstDataTs === Infinity) firstDataTs = fromAligned
    const gridStart = Math.max(fromAligned, firstDataTs - stepMs)
    const fullTs: number[] = []
    for (let t = gridStart; t <= toTs.getTime(); t += stepMs) fullTs.push(t)
    timestamps = fullTs.length >= 2 ? fullTs : Array.from(tsFromData).sort((a, b) => a - b)
  } else {
    timestamps = Array.from(tsFromData).sort((a, b) => a - b)
  }

  const n = timestamps.length
  const ins = maps.map(m => timestamps.map(t => m.inMap.get(t) ?? 0))
  const outs = maps.map(m => timestamps.map(t => m.outMap.get(t) ?? 0))
  const totalIn = new Array(n).fill(0)
  const totalOut = new Array(n).fill(0)
  for (let s = 0; s < series.length; s++) {
    for (let i = 0; i < n; i++) { totalIn[i] += ins[s][i]; totalOut[i] += outs[s][i] }
  }
  let maxVal = 0
  for (let i = 0; i < n; i++) maxVal = Math.max(maxVal, totalIn[i], totalOut[i])

  let p95In = 0, p95Out = 0
  if (n > 1) {
    const idx = Math.min(Math.floor(n * 0.95), n - 1)
    p95In = [...totalIn].sort((a, b) => a - b)[idx]
    p95Out = [...totalOut].sort((a, b) => a - b)[idx]
  }

  return {
    timestamps, ins, outs, totalIn, totalOut,
    maxVal: maxVal || 1,
    hasSeries: series.length > 0 && n > 0,
    hasTraffic: maxVal > 0,
    p95In, p95Out,
  }
}

// ── geometry + SVG ───────────────────────────────────────────────────────────

export interface ChartGeometry {
  W: number
  H: number
  PAD_T: number
  PAD_B: number
  PAD_L: number
  PAD_R: number
  MID: number
}

export function chartGeometry(width: number, height: number, hasTitle: boolean): ChartGeometry {
  const PAD_T = hasTitle ? 30 : 14
  const PAD_B = height <= 200 ? 32 : 36
  return { W: width, H: height, PAD_T, PAD_B, PAD_L: 72, PAD_R: 12, MID: PAD_T + (height - PAD_T - PAD_B) / 2 }
}

export function xAtIndex(g: ChartGeometry, n: number, i: number): number {
  const step = n > 1 ? (g.W - g.PAD_L - g.PAD_R) / (n - 1) : 0
  return g.PAD_L + i * step
}

export function fmtTick(ts: number, hours: number): string {
  const d = new Date(ts)
  const hm = d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
  if (hours <= 24) return hm
  // Zoomed windows of a few days need the hour too; very long ones need the year
  if (hours <= 72) return d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' }) + ' ' + hm
  if (hours > 24 * 400) return d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: '2-digit' })
  return d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' })
}

const MUTED = '#5f6c72'
const AXIS = '#9aa8ae'

/** Static SVG for a stacked in/out chart (in = up, out = down, rrdtool-style steps). */
export function renderChartSVG(
  model: ChartModel,
  series: ChartSeries[],
  g: ChartGeometry,
  opts: { title?: string; hours: number; showP95?: boolean; emptyText: string },
): string {
  const { W, H, PAD_T, PAD_B, PAD_L, PAD_R, MID } = g
  const title = opts.title
    ? `<text x="${PAD_L + (W - PAD_L - PAD_R) / 2}" y="18" fill="#13252c" font-size="13" font-weight="600" text-anchor="middle">${esc(opts.title)}</text>`
    : ''

  if (!model.hasSeries || !model.hasTraffic) {
    return `<svg viewBox="0 0 ${W} ${H}" class="traffic-chart-svg" xmlns="http://www.w3.org/2000/svg">${title}
  <text x="${W / 2}" y="${H / 2 + 5}" text-anchor="middle" fill="${MUTED}" font-size="13">${esc(opts.emptyText)}</text></svg>`
  }

  const { timestamps, ins, outs, maxVal } = model
  const n = timestamps.length
  const USABLE = MID - PAD_T
  const toY = (v: number, dir: 'in' | 'out') => {
    const scaled = (v / maxVal) * USABLE
    return dir === 'in' ? MID - scaled : MID + scaled
  }
  const xAt = (i: number) => xAtIndex(g, n, i)

  const inAreas: string[] = [], inLines: string[] = []
  const outAreas: string[] = [], outLines: string[] = []
  const cumIn = new Array(n).fill(0)
  const cumOut = new Array(n).fill(0)

  for (let s = 0; s < series.length; s++) {
    const color = series[s].color
    const layerHasIn = ins[s].some(v => v > 0)
    const layerHasOut = outs[s].some(v => v > 0)

    const prevIn = [...cumIn]
    for (let i = 0; i < n; i++) cumIn[i] += ins[s][i]
    if (layerHasIn) {
      let top = `M${xAt(0).toFixed(1)},${toY(cumIn[0], 'in').toFixed(1)}`
      for (let i = 1; i < n; i++) top += ` H${xAt(i).toFixed(1)} V${toY(cumIn[i], 'in').toFixed(1)}`
      let bot = ''
      for (let i = n - 2; i >= 0; i--) bot += ` V${toY(prevIn[i], 'in').toFixed(1)} H${xAt(i).toFixed(1)}`
      inAreas.push(`<path d="${top}${bot} Z" fill="${hexToRgba(color, 0.82)}"/>`)
      inLines.push(`<path d="${top}" fill="none" stroke="${hexToRgba(color, 0.95)}" stroke-width="1.3"/>`)
    }

    const prevOut = [...cumOut]
    for (let i = 0; i < n; i++) cumOut[i] += outs[s][i]
    if (layerHasOut) {
      let top = `M${xAt(0).toFixed(1)},${toY(cumOut[0], 'out').toFixed(1)}`
      for (let i = 1; i < n; i++) top += ` H${xAt(i).toFixed(1)} V${toY(cumOut[i], 'out').toFixed(1)}`
      let bot = ''
      for (let i = n - 2; i >= 0; i--) bot += ` V${toY(prevOut[i], 'out').toFixed(1)} H${xAt(i).toFixed(1)}`
      outAreas.push(`<path d="${top}${bot} Z" fill="${hexToRgba(color, 0.65)}"/>`)
      outLines.push(`<path d="${top}" fill="none" stroke="${hexToRgba(color, 0.85)}" stroke-width="1.1"/>`)
    }
  }

  // X axis: 5 ticks for ≤24h, 3 otherwise
  const xLabels: string[] = []
  if (n >= 2) {
    const yLbl = H - 9
    const defs = opts.hours <= 24
      ? [[0, 'start'], [Math.floor(n * 0.25), 'middle'], [Math.floor(n / 2), 'middle'], [Math.floor(n * 0.75), 'middle'], [n - 1, 'end']] as const
      : [[0, 'start'], [Math.floor(n / 2), 'middle'], [n - 1, 'end']] as const
    for (const [idx, anchor] of defs) {
      const x = xAt(idx).toFixed(1)
      xLabels.push(`<line x1="${x}" y1="${H - PAD_B + 1}" x2="${x}" y2="${H - PAD_B + 5}" stroke="${AXIS}" stroke-width="1"/>`)
      xLabels.push(`<text x="${x}" y="${yLbl}" fill="${MUTED}" font-size="11" text-anchor="${anchor}">${fmtTick(timestamps[idx], opts.hours)}</text>`)
    }
  }

  // Y axis
  const yAxis: string[] = []
  const yGrid: string[] = []
  for (const t of [
    { frac: 1.0, dir: 'in' as const }, { frac: 0.5, dir: 'in' as const }, { frac: 0, dir: 'in' as const },
    { frac: 0.5, dir: 'out' as const }, { frac: 1.0, dir: 'out' as const },
  ]) {
    const y = t.frac === 0 ? MID : toY(maxVal * t.frac, t.dir)
    const label = t.frac === 0 ? '0' : fmtBps(maxVal * t.frac)
    yAxis.push(`<text x="${PAD_L - 7}" y="${(y + 4).toFixed(1)}" fill="${MUTED}" font-size="11" text-anchor="end">${label}</text>`)
    yAxis.push(`<line x1="${PAD_L - 4}" y1="${y.toFixed(1)}" x2="${PAD_L}" y2="${y.toFixed(1)}" stroke="${AXIS}" stroke-width="1"/>`)
    if (t.frac > 0) {
      yGrid.push(`<line x1="${PAD_L}" y1="${y.toFixed(1)}" x2="${W - PAD_R}" y2="${y.toFixed(1)}" stroke="rgba(19,37,44,0.12)" stroke-width="0.8" stroke-dasharray="4 3"/>`)
    }
  }

  // P95 markers, labelled so the dashed red line explains itself
  const p95: string[] = []
  if (opts.showP95) {
    for (const [v, dir] of [[model.p95In, 'in'], [model.p95Out, 'out']] as const) {
      if (v <= 0) continue
      const y = toY(v, dir)
      p95.push(`<line x1="${PAD_L}" y1="${y.toFixed(1)}" x2="${W - PAD_R}" y2="${y.toFixed(1)}" stroke="rgba(200,40,40,0.9)" stroke-width="1.3" stroke-dasharray="6 3"/>`)
      const ty = dir === 'in' ? y - 4 : y + 12
      p95.push(`<text x="${W - PAD_R - 2}" y="${ty.toFixed(1)}" fill="rgb(170,30,30)" font-size="10" font-weight="600" text-anchor="end" paint-order="stroke" stroke="rgba(240,233,222,0.9)" stroke-width="3">P95 ${fmtBps(v)}</text>`)
    }
  }

  return `<svg viewBox="0 0 ${W} ${H}" class="traffic-chart-svg" xmlns="http://www.w3.org/2000/svg">
  ${yGrid.join('')}
  <line x1="${PAD_L}" y1="${PAD_T}" x2="${W - PAD_R}" y2="${PAD_T}" stroke="rgba(19,37,44,0.18)" stroke-width="0.8"/>
  <line x1="${PAD_L}" y1="${H - PAD_B}" x2="${W - PAD_R}" y2="${H - PAD_B}" stroke="rgba(19,37,44,0.18)" stroke-width="0.8"/>
  ${inAreas.join('')}${outAreas.join('')}${inLines.join('')}${outLines.join('')}
  <line x1="${PAD_L}" y1="${MID}" x2="${W - PAD_R}" y2="${MID}" stroke="rgba(19,37,44,0.45)" stroke-width="1"/>
  <line x1="${PAD_L}" y1="${PAD_T}" x2="${PAD_L}" y2="${H - PAD_B}" stroke="${AXIS}" stroke-width="1"/>
  ${p95.join('')}
  ${yAxis.join('')}
  ${title}
  ${xLabels.join('')}
</svg>`
}
