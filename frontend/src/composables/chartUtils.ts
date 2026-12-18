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

export function fmtBps(bps: number): string {
  if (bps >= 1e12) return (bps / 1e12).toFixed(2) + ' Tbps'
  if (bps >= 1e9)  return (bps / 1e9).toFixed(2)  + ' Gbps'
  if (bps >= 1e6)  return (bps / 1e6).toFixed(2)  + ' Mbps'
  if (bps >= 1e3)  return (bps / 1e3).toFixed(0)  + ' Kbps'
  return bps.toFixed(0) + ' bps'
}

export function hexToRgba(hex: string, alpha: number): string {
  const h = hex.replace('#', '').padEnd(6, '0')
  const r = parseInt(h.slice(0, 2), 16)
  const g = parseInt(h.slice(2, 4), 16)
  const b = parseInt(h.slice(4, 6), 16)
  return `rgba(${r},${g},${b},${alpha})`
}

export function countryFlag(code: string | null): string {
  if (!code || code.length !== 2) return ''
  return code.toUpperCase().split('').map(c => String.fromCodePoint(127397 + c.charCodeAt(0))).join('')
}

export interface LinkSeriesItem {
  color_hex: string
  tag: string
  buckets: {
    bucket_start: string
    bytes_v4_in: number
    bytes_v4_out: number
    bytes_v6_in: number
    bytes_v6_out: number
  }[]
}

/**
 * Build a stacked-area SVG chart for per-link traffic (in=positive, out=negative axis).
 *
 * @param hours  - time range in hours, used to choose axis label format and tick density
 * @param height - chart height in px (default 300 for TopAS, 200 for VerAS)
 * @param showP95    - draw the 95th-percentile marker line (VerAS only)
 * @param showLegend - append an HTML legend block after the SVG (VerAS only)
 */
export function buildStackedSVG(
  linkSeries: LinkSeriesItem[],
  mode: 'ipv4' | 'ipv6',
  title: string,
  bSecs: number,
  hours: number,
  height = 300,
  showP95 = false,
  showLegend = false,
  fromTs?: Date,
  toTs?: Date,
): string {
  const W = 600, H = height
  const PAD_T = 30, PAD_B = height <= 200 ? 32 : 36, PAD_L = 72, PAD_R = 12
  const MID = H / 2
  const USABLE = MID - PAD_T
  const CHART_W = W - PAD_L - PAD_R

  if (!linkSeries.length) {
    return `<svg viewBox="0 0 ${W} ${H}" class="as-chart"><text x="${W/2}" y="${H/2}" text-anchor="middle" fill="#5f6c72" font-size="14">Sem dados</text></svg>`
  }

  // Pre-index buckets → O(1) lookup instead of O(n) find() per timestamp
  const seriesMaps = linkSeries.map(ls => {
    const inMap = new Map<number, number>()
    const outMap = new Map<number, number>()
    for (const b of ls.buckets) {
      const t = new Date(b.bucket_start).getTime()
      const rawIn  = mode === 'ipv4' ? b.bytes_v4_in  : b.bytes_v6_in
      const rawOut = mode === 'ipv4' ? b.bytes_v4_out : b.bytes_v6_out
      inMap.set(t, rawIn * 8 / bSecs)
      outMap.set(t, rawOut * 8 / bSecs)
    }
    return { inMap, outMap }
  })
  const getIn  = (li: number, ts: number) => seriesMaps[li].inMap.get(ts)  ?? 0
  const getOut = (li: number, ts: number) => seriesMaps[li].outMap.get(ts) ?? 0

  // Build full timestamp grid from requested range, zero-filling gaps.
  // Without this, the x-axis starts at the first data point and sparse data looks like bars.
  const tsFromData = new Set<number>()
  for (const { inMap } of seriesMaps) for (const t of inMap.keys()) tsFromData.add(t)
  let timestamps: number[]
  if (fromTs && toTs) {
    const stepMs = bSecs * 1000
    const fromAligned = Math.ceil(fromTs.getTime() / stepMs) * stepMs
    // Start grid from first actual data point (minus one bucket for context),
    // not from fromTs — avoids compressing real data into a tiny sliver when the
    // requested range is much wider than the available history.
    const firstDataTs = tsFromData.size > 0 ? Math.min(...tsFromData) : fromAligned
    const gridStart = Math.max(fromAligned, firstDataTs - stepMs)
    const fullTs: number[] = []
    for (let t = gridStart; t <= toTs.getTime(); t += stepMs) fullTs.push(t)
    timestamps = fullTs.length >= 2 ? fullTs : Array.from(tsFromData).sort()
  } else {
    timestamps = Array.from(tsFromData).sort()
  }
  if (!timestamps.length) return `<svg viewBox="0 0 ${W} ${H}" class="as-chart"></svg>`

  const n = timestamps.length
  const step = n > 1 ? CHART_W / (n - 1) : CHART_W

  let maxVal = 0
  for (const ts of timestamps) {
    let sumIn = 0, sumOut = 0
    for (let li = 0; li < linkSeries.length; li++) { sumIn += getIn(li, ts); sumOut += getOut(li, ts) }
    maxVal = Math.max(maxVal, sumIn, sumOut)
  }
  if (maxVal === 0) maxVal = 1

  const toY = (v: number, dir: 'in' | 'out') => {
    const scaled = (v / maxVal) * USABLE
    return dir === 'in' ? MID - scaled : MID + scaled
  }
  const xAt = (i: number) => PAD_L + i * step

  // P95 (only when showP95 = true)
  let p95In = 0, p95Out = 0
  if (showP95 && n > 1) {
    const totalIn  = timestamps.map(ts => { let s = 0; for (let li = 0; li < linkSeries.length; li++) s += getIn(li, ts);  return s })
    const totalOut = timestamps.map(ts => { let s = 0; for (let li = 0; li < linkSeries.length; li++) s += getOut(li, ts); return s })
    const p95Idx = Math.min(Math.floor(n * 0.95), n - 1)
    p95In  = [...totalIn].sort((a, b) => a - b)[p95Idx]
    p95Out = [...totalOut].sort((a, b) => a - b)[p95Idx]
  }

  // Stacked step paths (H/V — rrdtool style)
  const inAreas: string[] = [], inLines: string[] = []
  const outAreas: string[] = [], outLines: string[] = []
  const cumIn  = new Array(n).fill(0)
  const cumOut = new Array(n).fill(0)

  for (let li = 0; li < linkSeries.length; li++) {
    const color = linkSeries[li].color_hex

    const prevIn = [...cumIn]
    for (let i = 0; i < n; i++) cumIn[i] += getIn(li, timestamps[i])
    let topIn = `M${xAt(0).toFixed(1)},${toY(cumIn[0], 'in').toFixed(1)}`
    for (let i = 1; i < n; i++) topIn += ` H${xAt(i).toFixed(1)} V${toY(cumIn[i], 'in').toFixed(1)}`
    let botIn = ''
    for (let i = n - 2; i >= 0; i--) botIn += ` V${toY(prevIn[i], 'in').toFixed(1)} H${xAt(i).toFixed(1)}`
    inAreas.push(`<path d="${topIn}${botIn} Z" fill="${hexToRgba(color, 0.82)}"/>`)
    inLines.push(`<path d="${topIn}" fill="none" stroke="${hexToRgba(color, 0.95)}" stroke-width="1.4"/>`)

    const prevOut = [...cumOut]
    for (let i = 0; i < n; i++) cumOut[i] += getOut(li, timestamps[i])
    let topOut = `M${xAt(0).toFixed(1)},${toY(cumOut[0], 'out').toFixed(1)}`
    for (let i = 1; i < n; i++) topOut += ` H${xAt(i).toFixed(1)} V${toY(cumOut[i], 'out').toFixed(1)}`
    let botOut = ''
    for (let i = n - 2; i >= 0; i--) botOut += ` V${toY(prevOut[i], 'out').toFixed(1)} H${xAt(i).toFixed(1)}`
    outAreas.push(`<path d="${topOut}${botOut} Z" fill="${hexToRgba(color, 0.65)}"/>`)
    outLines.push(`<path d="${topOut}" fill="none" stroke="${hexToRgba(color, 0.85)}" stroke-width="1.2"/>`)
  }

  // X-axis labels — 5 ticks for 24h ranges, 3 ticks otherwise
  const xLabels: string[] = []
  if (n >= 2) {
    const fmtTs = (ts: number) => {
      const d = new Date(ts)
      return hours <= 24
        ? d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
        : d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' })
    }
    const yLbl = H - 9
    const tickDefs: Array<{ idx: number; anchor: string }> = hours <= 24
      ? [
          { idx: 0,                    anchor: 'start'  },
          { idx: Math.floor(n * 0.25), anchor: 'middle' },
          { idx: Math.floor(n / 2),    anchor: 'middle' },
          { idx: Math.floor(n * 0.75), anchor: 'middle' },
          { idx: n - 1,                anchor: 'end'    },
        ]
      : [
          { idx: 0,                 anchor: 'start'  },
          { idx: Math.floor(n / 2), anchor: 'middle' },
          { idx: n - 1,             anchor: 'end'    },
        ]
    for (const td of tickDefs) {
      const x = xAt(td.idx).toFixed(1)
      xLabels.push(`<line x1="${x}" y1="${H - PAD_B + 1}" x2="${x}" y2="${H - PAD_B + 5}" stroke="#9aa8ae" stroke-width="1"/>`)
      xLabels.push(`<text x="${x}" y="${yLbl}" fill="#5f6c72" font-size="11" text-anchor="${td.anchor}">${fmtTs(timestamps[td.idx])}</text>`)
    }
  }

  // Y-axis
  const yAxisLabels: string[] = []
  const yGridLines: string[] = []
  for (const tick of [
    { frac: 1.0, label: fmtBps(maxVal),       dir: 'in'  as const },
    { frac: 0.5, label: fmtBps(maxVal * 0.5), dir: 'in'  as const },
    { frac: 0.0, label: '0',                  dir: 'in'  as const },
    { frac: 0.5, label: fmtBps(maxVal * 0.5), dir: 'out' as const },
    { frac: 1.0, label: fmtBps(maxVal),       dir: 'out' as const },
  ]) {
    const yPos = tick.frac === 0 ? MID : toY(maxVal * tick.frac, tick.dir)
    yAxisLabels.push(`<text x="${PAD_L - 7}" y="${yPos + 4}" fill="#5f6c72" font-size="11" text-anchor="end">${tick.label}</text>`)
    yAxisLabels.push(`<line x1="${PAD_L - 4}" y1="${yPos}" x2="${PAD_L}" y2="${yPos}" stroke="#9aa8ae" stroke-width="1"/>`)
    if (tick.frac > 0) {
      yGridLines.push(`<line x1="${PAD_L}" y1="${yPos}" x2="${W - PAD_R}" y2="${yPos}" stroke="rgba(19,37,44,0.12)" stroke-width="0.8" stroke-dasharray="4 3"/>`)
    }
  }

  // P95 lines
  const p95Els: string[] = []
  if (showP95 && p95In > 0) {
    const yp = toY(p95In, 'in')
    if (yp >= PAD_T)
      p95Els.push(`<line x1="${PAD_L}" y1="${yp.toFixed(1)}" x2="${W - PAD_R}" y2="${yp.toFixed(1)}" stroke="rgba(220,50,50,0.85)" stroke-width="1.4" stroke-dasharray="6 3"/>`)
  }
  if (showP95 && p95Out > 0) {
    const yp = toY(p95Out, 'out')
    if (yp <= H - PAD_B)
      p95Els.push(`<line x1="${PAD_L}" y1="${yp.toFixed(1)}" x2="${W - PAD_R}" y2="${yp.toFixed(1)}" stroke="rgba(220,50,50,0.85)" stroke-width="1.4" stroke-dasharray="6 3"/>`)
  }

  // Legend block (appended as HTML after SVG close tag)
  const legendHtml = showLegend && linkSeries.length > 0
    ? `<div class="chart-legend">${linkSeries.map(ls =>
        `<span class="chart-legend-item"><span class="chart-legend-dot" style="background:#${esc(ls.color_hex)}"></span>${esc(ls.tag)}</span>`
      ).join('')}</div>`
    : ''

  return `
<svg viewBox="0 0 ${W} ${H}" class="as-chart" xmlns="http://www.w3.org/2000/svg">
  ${yGridLines.join('')}
  <line x1="${PAD_L}" y1="${MID}" x2="${W - PAD_R}" y2="${MID}" stroke="rgba(19,37,44,0.28)" stroke-width="1.5"/>
  <line x1="${PAD_L}" y1="${PAD_T}" x2="${W - PAD_R}" y2="${PAD_T}" stroke="rgba(19,37,44,0.18)" stroke-width="0.8"/>
  <line x1="${PAD_L}" y1="${H - PAD_B}" x2="${W - PAD_R}" y2="${H - PAD_B}" stroke="rgba(19,37,44,0.18)" stroke-width="0.8"/>
  <line x1="${PAD_L}" y1="${PAD_T}" x2="${PAD_L}" y2="${H - PAD_B}" stroke="#9aa8ae" stroke-width="1"/>
  ${inAreas.join('')}
  ${outAreas.join('')}
  ${inLines.join('')}
  ${outLines.join('')}
  ${p95Els.join('')}
  ${yAxisLabels.join('')}
  ${title ? `<text x="${PAD_L + CHART_W / 2}" y="16" fill="#13252c" font-size="13" font-weight="600" text-anchor="middle">${esc(title)}</text>` : ''}
  ${xLabels.join('')}
</svg>${legendHtml}`
}
