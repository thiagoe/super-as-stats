<script setup lang="ts">
import { ref, watch, onMounted } from 'vue'
import AppLayout from '../components/AppLayout.vue'
import http, {
  type LinkUsageResponse,
  type LinkUsageLinkItem,
  type LinkUsageASItem,
  type LinkUsageSeriesPoint,
} from '../api'
import { fmt, fmtBps, hexToRgba, rangeParams, RANGE_LABELS, RANGE_WINDOW_LABEL } from '../composables/chartUtils'

// ── AS palette (10 colors matching mock-ui) ────────────────────────────────────
const AS_PALETTE = [
  '#1F77B4', '#9BD36A', '#FF9C9C', '#F9B35A', '#C4A1D8',
  '#8DB7D6', '#58A63A', '#E53935', '#F28C18', '#7E57C2',
]

// ── state ─────────────────────────────────────────────────────────────────────
const range = ref<'24h' | '7d' | '30d' | '90d'>('24h')
const data = ref<LinkUsageLinkItem[]>([])
const loading = ref(false)
const error = ref('')
const bucketSecs = ref(300)
const rangeFrom = ref<Date>(new Date(Date.now() - 86_400_000))
const rangeTo = ref<Date>(new Date())

// ── data ──────────────────────────────────────────────────────────────────────
async function loadUsage() {
  loading.value = true
  error.value = ''
  try {
    const rp = rangeParams(range.value)
    rangeFrom.value = new Date(rp.from)
    rangeTo.value = new Date(rp.to)
    const { data: d } = await http.get<LinkUsageResponse>('/traffic/link-usage', {
      params: { ...rp, limit: 10 },
    })
    data.value = d.links
    bucketSecs.value = d.bucket_seconds ?? 300
  } catch {
    error.value = 'Erro ao carregar dados'
  } finally {
    loading.value = false
  }
}

watch(range, loadUsage)
onMounted(loadUsage)

// ── stacked SVG (by AS, not by link) ─────────────────────────────────────────
interface ASSeries {
  asn: number
  color: string
  points: LinkUsageSeriesPoint[]
}

function buildAsSvg(asSeries: ASSeries[], mode: 'ipv4' | 'ipv6', title: string, bSecs: number, fromTs?: Date, toTs?: Date): string {
  const W = 760, H = 340
  const PAD_T = 30, PAD_B = 32, PAD_L = 68, PAD_R = 10, MID = H / 2
  const USABLE = MID - PAD_T
  const CHART_W = W - PAD_L - PAD_R

  if (!asSeries.length) {
    return `<svg viewBox="0 0 ${W} ${H}" class="link-chart"><text x="${W/2}" y="${H/2}" text-anchor="middle" fill="#5f6c72" font-size="12">Sem dados</text></svg>`
  }

  const tsFromData = new Set<number>()
  for (const as of asSeries) {
    for (const pt of as.points) tsFromData.add(new Date(pt.bucket_start).getTime())
  }
  let timestamps: number[]
  if (fromTs && toTs) {
    const stepMs = bSecs * 1000
    const fromAligned = Math.ceil(fromTs.getTime() / stepMs) * stepMs
    const firstDataTs = tsFromData.size > 0 ? Math.min(...tsFromData) : fromAligned
    const gridStart = Math.max(fromAligned, firstDataTs - stepMs)
    const fullTs: number[] = []
    for (let t = gridStart; t <= toTs.getTime(); t += stepMs) fullTs.push(t)
    timestamps = fullTs.length >= 2 ? fullTs : Array.from(tsFromData).sort()
  } else {
    timestamps = Array.from(tsFromData).sort()
  }
  if (!timestamps.length) return `<svg viewBox="0 0 ${W} ${H}" class="link-chart"></svg>`

  const n = timestamps.length
  const step = n > 1 ? CHART_W / (n - 1) : CHART_W

  // Pre-index points → O(1) lookup
  const seriesMaps = asSeries.map(as => {
    const inMap = new Map<number, number>()
    const outMap = new Map<number, number>()
    for (const pt of as.points) {
      const t = new Date(pt.bucket_start).getTime()
      const rawIn  = mode === 'ipv4' ? pt.bytes_v4_in  : pt.bytes_v6_in
      const rawOut = mode === 'ipv4' ? pt.bytes_v4_out : pt.bytes_v6_out
      inMap.set(t, rawIn * 8 / bSecs)
      outMap.set(t, rawOut * 8 / bSecs)
    }
    return { inMap, outMap }
  })
  const getIn  = (si: number, ts: number) => seriesMaps[si].inMap.get(ts)  ?? 0
  const getOut = (si: number, ts: number) => seriesMaps[si].outMap.get(ts) ?? 0

  let maxVal = 0
  for (const ts of timestamps) {
    let sumIn = 0, sumOut = 0
    for (let si = 0; si < asSeries.length; si++) { sumIn += getIn(si, ts); sumOut += getOut(si, ts) }
    maxVal = Math.max(maxVal, sumIn, sumOut)
  }
  if (maxVal === 0) maxVal = 1

  const toY = (v: number, dir: 'in' | 'out') => {
    const scaled = (v / maxVal) * USABLE
    return dir === 'in' ? MID - scaled : MID + scaled
  }
  const xAt = (i: number) => PAD_L + i * step

  const inAreas: string[] = [], inLines: string[] = []
  const outAreas: string[] = [], outLines: string[] = []
  const cumIn = new Array(n).fill(0)
  const cumOut = new Array(n).fill(0)

  for (let si = 0; si < asSeries.length; si++) {
    const color = asSeries[si].color
    const prevIn = [...cumIn]
    for (let i = 0; i < n; i++) cumIn[i] += getIn(si, timestamps[i])
    let topIn = `M${xAt(0).toFixed(1)},${toY(cumIn[0], 'in').toFixed(1)}`
    for (let i = 1; i < n; i++) topIn += ` H${xAt(i).toFixed(1)} V${toY(cumIn[i], 'in').toFixed(1)}`
    let botIn = ''
    for (let i = n - 2; i >= 0; i--) botIn += ` V${toY(prevIn[i], 'in').toFixed(1)} H${xAt(i).toFixed(1)}`
    inAreas.push(`<path d="${topIn}${botIn} Z" fill="${hexToRgba(color, 0.82)}"/>`)
    inLines.push(`<path d="${topIn}" fill="none" stroke="${hexToRgba(color, 0.95)}" stroke-width="1.2"/>`)

    const prevOut = [...cumOut]
    for (let i = 0; i < n; i++) cumOut[i] += getOut(si, timestamps[i])
    let topOut = `M${xAt(0).toFixed(1)},${toY(cumOut[0], 'out').toFixed(1)}`
    for (let i = 1; i < n; i++) topOut += ` H${xAt(i).toFixed(1)} V${toY(cumOut[i], 'out').toFixed(1)}`
    let botOut = ''
    for (let i = n - 2; i >= 0; i--) botOut += ` V${toY(prevOut[i], 'out').toFixed(1)} H${xAt(i).toFixed(1)}`
    outAreas.push(`<path d="${topOut}${botOut} Z" fill="${hexToRgba(color, 0.65)}"/>`)
    outLines.push(`<path d="${topOut}" fill="none" stroke="${hexToRgba(color, 0.85)}" stroke-width="1.0"/>`)
  }

  const xLabels: string[] = []
  if (n >= 2) {
    const fmtTs = (ts: number) => {
      const d = new Date(ts)
      return range.value === '24h'
        ? d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
        : d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' })
    }
    const yLbl = H - 9
    xLabels.push(`<line x1="${xAt(0).toFixed(1)}" y1="${H - PAD_B + 1}" x2="${xAt(0).toFixed(1)}" y2="${H - PAD_B + 5}" stroke="#9aa8ae" stroke-width="1"/>`)
    xLabels.push(`<text x="${xAt(0).toFixed(1)}" y="${yLbl}" fill="#5f6c72" font-size="11" text-anchor="start">${fmtTs(timestamps[0])}</text>`)
    const mid = Math.floor(n / 2)
    xLabels.push(`<line x1="${xAt(mid).toFixed(1)}" y1="${H - PAD_B + 1}" x2="${xAt(mid).toFixed(1)}" y2="${H - PAD_B + 5}" stroke="#9aa8ae" stroke-width="1"/>`)
    xLabels.push(`<text x="${xAt(mid).toFixed(1)}" y="${yLbl}" fill="#5f6c72" font-size="11" text-anchor="middle">${fmtTs(timestamps[mid])}</text>`)
    xLabels.push(`<line x1="${xAt(n-1).toFixed(1)}" y1="${H - PAD_B + 1}" x2="${xAt(n-1).toFixed(1)}" y2="${H - PAD_B + 5}" stroke="#9aa8ae" stroke-width="1"/>`)
    xLabels.push(`<text x="${xAt(n - 1).toFixed(1)}" y="${yLbl}" fill="#5f6c72" font-size="11" text-anchor="end">${fmtTs(timestamps[n - 1])}</text>`)
  }

  const yAxisLabels: string[] = []
  const yGridLines: string[] = []
  const yTicks: Array<{ frac: number; label: string; dir: 'in' | 'out' }> = [
    { frac: 1.0, label: fmtBps(maxVal),       dir: 'in'  },
    { frac: 0.5, label: fmtBps(maxVal * 0.5), dir: 'in'  },
    { frac: 0.0, label: '0',                  dir: 'in'  },
    { frac: 0.5, label: fmtBps(maxVal * 0.5), dir: 'out' },
    { frac: 1.0, label: fmtBps(maxVal),       dir: 'out' },
  ]
  for (const tick of yTicks) {
    const yPos = tick.frac === 0 ? MID : toY(maxVal * tick.frac, tick.dir)
    yAxisLabels.push(`<text x="${PAD_L - 7}" y="${yPos + 4}" fill="#5f6c72" font-size="11" text-anchor="end">${tick.label}</text>`)
    yAxisLabels.push(`<line x1="${PAD_L - 4}" y1="${yPos}" x2="${PAD_L}" y2="${yPos}" stroke="#9aa8ae" stroke-width="1"/>`)
    if (tick.frac > 0) {
      yGridLines.push(`<line x1="${PAD_L}" y1="${yPos}" x2="${W - PAD_R}" y2="${yPos}" stroke="rgba(19,37,44,0.12)" stroke-width="0.8" stroke-dasharray="4 3"/>`)
    }
  }

  return `
<svg viewBox="0 0 ${W} ${H}" class="link-chart" xmlns="http://www.w3.org/2000/svg">
  ${yGridLines.join('')}
  <line x1="${PAD_L}" y1="${MID}" x2="${W - PAD_R}" y2="${MID}" stroke="rgba(19,37,44,0.28)" stroke-width="1.5"/>
  <line x1="${PAD_L}" y1="${PAD_T}" x2="${W - PAD_R}" y2="${PAD_T}" stroke="rgba(188,72,50,0.35)" stroke-width="0.8" stroke-dasharray="4 3"/>
  <line x1="${PAD_L}" y1="${H - PAD_B}" x2="${W - PAD_R}" y2="${H - PAD_B}" stroke="rgba(188,72,50,0.35)" stroke-width="0.8" stroke-dasharray="4 3"/>
  <line x1="${PAD_L}" y1="${PAD_T}" x2="${PAD_L}" y2="${H - PAD_B}" stroke="#9aa8ae" stroke-width="1"/>
  ${inAreas.join('')}
  ${outAreas.join('')}
  ${inLines.join('')}
  ${outLines.join('')}
  ${yAxisLabels.join('')}
  ${title ? `<text x="${PAD_L + CHART_W / 2}" y="18" fill="#13252c" font-size="12" font-weight="600" text-anchor="middle">${title}</text>` : ''}
  ${xLabels.join('')}
</svg>`
}

function buildAsSeries(linkItem: LinkUsageLinkItem, mode: 'ipv4' | 'ipv6'): ASSeries[] {
  return linkItem.items.map((item, idx) => ({
    asn: item.asn,
    color: AS_PALETTE[idx % AS_PALETTE.length],
    points: item.series,
  }))
}

function modeTotal(item: LinkUsageASItem, mode: 'ipv4' | 'ipv6'): number {
  return item.series.reduce((s, pt) =>
    s + (mode === 'ipv4' ? pt.bytes_v4_in + pt.bytes_v4_out : pt.bytes_v6_in + pt.bytes_v6_out), 0)
}
</script>

<template>
  <AppLayout>
    <div class="page-header">
      <span class="page-title">Uso do link</span>
      <div class="range-tabs">
        <button
          v-for="r in (['24h','7d','30d','90d'] as const)"
          :key="r"
          class="range-btn"
          :class="{ active: range === r }"
          @click="range = r"
        >{{ RANGE_LABELS[r] }}</button>
      </div>
    </div>

    <div class="usage-feed">
        <div class="feed-titlebar">
          <h3>Top 10 AS — por uso do link <span>({{ RANGE_WINDOW_LABEL[range] }})</span></h3>
          <span class="feed-hint">⬆ Tráfego de entrada &nbsp; ⬇ Tráfego de saída</span>
        </div>

        <div v-if="loading" class="state-msg">Carregando…</div>
        <div v-else-if="error" class="error-msg" style="padding:20px">{{ error }}</div>
        <div v-else-if="data.length === 0" class="state-msg">Sem dados para o período selecionado.</div>

        <article
          v-for="linkItem in data"
          :key="linkItem.monitored_link_id"
          class="link-panel card"
        >
          <div class="link-panel__heading">
            <span class="link-panel__dot" :style="{ background: '#' + linkItem.color_hex }" />
            <span>{{ linkItem.description || linkItem.tag }}</span>
          </div>

          <div class="link-panel__graphs">
            <!-- IPv4 -->
            <div class="link-panel__graph-col">
              <div
                class="chart-wrap"
                v-html="buildAsSvg(buildAsSeries(linkItem, 'ipv4'), 'ipv4', `${linkItem.description || linkItem.tag} — IPv4`, bucketSecs, rangeFrom, rangeTo)"
              />
              <div class="as-legend">
                <div
                  v-for="(as, idx) in linkItem.items"
                  :key="as.asn"
                  class="as-legend__item"
                >
                  <span class="as-legend__dot" :style="{ background: AS_PALETTE[idx % AS_PALETTE.length] }" />
                  <span class="as-legend__text">AS{{ as.asn }}<template v-if="as.as_name"> ({{ as.as_name }})</template></span>
                </div>
              </div>
            </div>

            <!-- IPv6 -->
            <div class="link-panel__graph-col">
              <div
                class="chart-wrap"
                v-html="buildAsSvg(buildAsSeries(linkItem, 'ipv6'), 'ipv6', `${linkItem.description || linkItem.tag} — IPv6`, bucketSecs, rangeFrom, rangeTo)"
              />
              <div class="as-legend">
                <div
                  v-for="(as, idx) in linkItem.items"
                  :key="as.asn"
                  class="as-legend__item"
                >
                  <span class="as-legend__dot" :style="{ background: AS_PALETTE[idx % AS_PALETTE.length] }" />
                  <span class="as-legend__text">AS{{ as.asn }}<template v-if="as.as_name"> ({{ as.as_name }})</template></span>
                </div>
              </div>
            </div>
          </div>
        </article>
    </div>
  </AppLayout>
</template>

<style scoped>
/* feed */
.usage-feed { min-width: 0; }
.feed-titlebar { display: flex; align-items: baseline; gap: 16px; margin-bottom: 16px; }
.feed-titlebar h3 { font-size: 15px; font-weight: 600; }
.feed-titlebar h3 span { font-weight: 400; color: var(--text-muted); font-size: 13px; }
.feed-hint { font-size: 11px; color: var(--text-muted); margin-left: auto; }
.state-msg { text-align: center; color: var(--text-muted); padding: 60px 0; }

/* range tabs */
.range-tabs { display: flex; gap: 4px; }
.range-btn { padding: 5px 12px; font-size: 12px; background: var(--surface2); color: var(--text-muted); border: 1px solid var(--border); border-radius: var(--radius); cursor: pointer; transition: background 0.15s, color 0.15s; }
.range-btn:hover { color: var(--text); background: var(--border); }
.range-btn.active { background: var(--accent); color: #fff; border-color: var(--accent); }

/* link panel */
.link-panel { margin-bottom: 20px; padding: 16px 20px; }
.link-panel__heading {
  display: flex; align-items: center; gap: 10px;
  margin-bottom: 16px; padding-bottom: 12px;
  border-bottom: 2px solid var(--border);
  font-size: 15px; font-weight: 700; color: var(--text);
}
.link-panel__dot { width: 14px; height: 14px; border-radius: 3px; flex-shrink: 0; }

.link-panel__graphs { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
.link-panel__graph-col { min-width: 0; }

.chart-wrap { width: 100%; }
.chart-wrap :deep(svg.link-chart) {
  width: 100%;
  height: auto;
  display: block;
  background: var(--surface2);
  border-radius: 4px;
}

/* legend below chart — 2 columns, compact */
.as-legend {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 2px 8px;
  margin-top: 8px;
  padding: 6px 4px;
  background: var(--surface2);
  border-radius: 4px;
}
.as-legend__item {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 2px 4px;
  min-width: 0;
}
.as-legend__dot {
  width: 12px;
  height: 12px;
  border-radius: 2px;
  flex-shrink: 0;
}
.as-legend__text {
  font-size: 11px;
  color: var(--text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
