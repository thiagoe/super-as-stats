<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { MIN_SPAN_MS } from '../composables/timeRange'
import {
  buildChartModel, renderChartSVG, chartGeometry, fmtBps, cssColor,
  type ChartSeries,
} from '../composables/chartUtils'

const props = withDefaults(defineProps<{
  series: ChartSeries[]
  mode: 'ipv4' | 'ipv6'
  bucketSecs: number
  hours: number
  fromTs?: Date
  toTs?: Date
  width?: number
  height?: number
  title?: string
  showP95?: boolean
  showLegend?: boolean
  emptyText?: string
  clickable?: boolean
  clickHint?: string
  zoomable?: boolean
}>(), {
  width: 600,
  height: 300,
  showP95: false,
  showLegend: false,
  clickable: false,
  zoomable: false,
})

const emit = defineEmits<{ select: []; zoom: [from: Date, to: Date] }>()

const modeLabel = computed(() => (props.mode === 'ipv4' ? 'IPv4' : 'IPv6'))

const model = computed(() =>
  buildChartModel(props.series, props.mode, props.bucketSecs, props.fromTs, props.toTs))

const geom = computed(() => chartGeometry(props.width, props.height, !!props.title))

const svg = computed(() => renderChartSVG(model.value, props.series, geom.value, {
  title: props.title,
  hours: props.hours,
  showP95: props.showP95,
  emptyText: props.emptyText ?? (props.series.length ? `Sem tráfego ${modeLabel.value} no período` : 'Sem dados no período'),
}))

const interactive = computed(() => model.value.hasSeries && model.value.hasTraffic && model.value.timestamps.length > 1)

// Plot area as percentages of the chart box (the SVG scales with width, keeping aspect ratio)
const plotStyle = computed(() => {
  const g = geom.value
  return {
    left: `${(g.PAD_L / g.W) * 100}%`,
    right: `${(g.PAD_R / g.W) * 100}%`,
    top: `${(g.PAD_T / g.H) * 100}%`,
    bottom: `${(g.PAD_B / g.H) * 100}%`,
  }
})

// ── hover ────────────────────────────────────────────────────────────────────
const hoverIdx = ref<number | null>(null)
const tipLeft = ref(0)
const tipFlip = ref(false)
const plotEl = ref<HTMLElement | null>(null)
const boxEl = ref<HTMLElement | null>(null)

function idxAt(clientX: number): number {
  const r = plotEl.value!.getBoundingClientRect()
  const n = model.value.timestamps.length
  const frac = Math.min(1, Math.max(0, (clientX - r.left) / r.width))
  return Math.round(frac * (n - 1))
}

function onMove(e: MouseEvent) {
  if (!interactive.value || !plotEl.value || !boxEl.value) return
  hoverIdx.value = idxAt(e.clientX)
  const box = boxEl.value.getBoundingClientRect()
  tipLeft.value = e.clientX - box.left
  tipFlip.value = tipLeft.value > box.width / 2
}

function onLeave() {
  hoverIdx.value = null
}

// ── drag to zoom ─────────────────────────────────────────────────────────────
const dragStart = ref<number | null>(null)
const dragCur = ref<number | null>(null)
const dragMoved = ref(false) // true once the pointer moved far enough to be a drag, not a click
let dragStartX = 0
let suppressClick = false
const DRAG_THRESHOLD_PX = 6

function spanOf(a: number, b: number) {
  const ts = model.value.timestamps
  const lo = Math.min(a, b), hi = Math.max(a, b)
  return { from: new Date(ts[lo]), to: new Date(ts[hi] + props.bucketSecs * 1000) }
}

function onDown(e: MouseEvent) {
  if (!props.zoomable || e.button !== 0 || !plotEl.value) return
  e.preventDefault() // no text selection while dragging
  dragStart.value = dragCur.value = idxAt(e.clientX)
  dragStartX = e.clientX
  dragMoved.value = false
  window.addEventListener('mousemove', onDragMove)
  window.addEventListener('mouseup', onUp)
}

function onDragMove(e: MouseEvent) {
  if (dragStart.value === null || !plotEl.value) return
  if (Math.abs(e.clientX - dragStartX) >= DRAG_THRESHOLD_PX) dragMoved.value = true
  dragCur.value = idxAt(e.clientX)
}

function endDrag() {
  window.removeEventListener('mousemove', onDragMove)
  window.removeEventListener('mouseup', onUp)
  dragStart.value = dragCur.value = null
}

function onUp() {
  const a = dragStart.value, b = dragCur.value, moved = dragMoved.value
  endDrag()
  dragMoved.value = false
  if (a === null || b === null || a === b || !moved) return // a click, not a drag
  // A drag is never a click. The click (if any) fires right after mouseup, so
  // clear the flag on the next tick in case the button was released elsewhere.
  suppressClick = true
  window.setTimeout(() => { suppressClick = false }, 0)
  const { from, to } = spanOf(a, b)
  if (to.getTime() - from.getTime() >= MIN_SPAN_MS) emit('zoom', from, to)
}

onBeforeUnmount(endDrag)

const dragging = computed(() => dragMoved.value && dragStart.value !== null && dragCur.value !== null && dragStart.value !== dragCur.value)

const selection = computed(() => {
  if (!dragging.value) return null
  const n = model.value.timestamps.length
  const a = Math.min(dragStart.value!, dragCur.value!), b = Math.max(dragStart.value!, dragCur.value!)
  const { from, to } = spanOf(a, b)
  const tooShort = to.getTime() - from.getTime() < MIN_SPAN_MS
  const hm = (d: Date) => d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
  const dm = (d: Date) => d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' })
  const label = from.toDateString() === to.toDateString()
    ? `${dm(from)} ${hm(from)}–${hm(to)}`
    : `${dm(from)} ${hm(from)} – ${dm(to)} ${hm(to)}`
  return {
    left: `${(a / (n - 1)) * 100}%`,
    width: `${((b - a) / (n - 1)) * 100}%`,
    label: tooShort ? 'mínimo 30 min' : label,
    tooShort,
  }
})

const cursorPct = computed(() => {
  const n = model.value.timestamps.length
  return hoverIdx.value === null || n < 2 ? 0 : (hoverIdx.value / (n - 1)) * 100
})

function fmtBucket(ts: number): string {
  const start = new Date(ts)
  const end = new Date(ts + props.bucketSecs * 1000)
  const day = start.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' })
  if (props.bucketSecs >= 86_400) return start.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric' })
  const hm = (d: Date) => d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
  return `${day} ${hm(start)}–${hm(end)}`
}

const tip = computed(() => {
  const i = hoverIdx.value
  if (i === null || dragging.value) return null
  const m = model.value
  const rows = props.series
    .map((s, si) => ({ key: s.key, label: s.label, color: cssColor(s.color), vin: m.ins[si][i], vout: m.outs[si][i] }))
    .filter(r => r.vin > 0 || r.vout > 0)
    .sort((a, b) => (b.vin + b.vout) - (a.vin + a.vout))
  return {
    when: fmtBucket(m.timestamps[i]),
    rows: rows.slice(0, 12),
    hidden: Math.max(0, rows.length - 12),
    totalIn: m.totalIn[i],
    totalOut: m.totalOut[i],
  }
})

function onClick() {
  if (suppressClick) { suppressClick = false; return }
  if (props.clickable) emit('select')
}
</script>

<template>
  <div class="traffic-chart">
    <div
      ref="boxEl"
      class="traffic-chart__box"
      :class="{ 'is-clickable': clickable }"
      :title="clickable && hoverIdx === null ? clickHint : undefined"
      @click="onClick"
    >
      <div class="traffic-chart__svg" v-html="svg" />
      <div
        v-if="interactive"
        ref="plotEl"
        class="traffic-chart__plot"
        :class="{ 'is-zoomable': zoomable }"
        :style="plotStyle"
        @mousemove="onMove"
        @mouseleave="onLeave"
        @mousedown="onDown"
      >
        <div v-if="hoverIdx !== null && !dragging" class="traffic-chart__cursor" :style="{ left: cursorPct + '%' }" />
        <div
          v-if="selection"
          class="traffic-chart__sel"
          :class="{ 'is-short': selection.tooShort }"
          :style="{ left: selection.left, width: selection.width }"
        >
          <span class="traffic-chart__sel-label">{{ selection.label }}</span>
        </div>
      </div>

      <div
        v-if="tip"
        class="traffic-chart__tip"
        :class="{ 'is-flipped': tipFlip }"
        :style="{ left: tipLeft + 'px' }"
        role="tooltip"
      >
        <div class="tip-head">
          <span class="tip-mode">{{ modeLabel }}</span>
          <span class="tip-when">{{ tip.when }}</span>
        </div>
        <table class="tip-table">
          <thead>
            <tr><th /><th>⬆ entrada</th><th>⬇ saída</th></tr>
          </thead>
          <tbody>
            <tr v-for="r in tip.rows" :key="r.key">
              <td class="tip-label"><span class="tip-dot" :style="{ background: r.color }" />{{ r.label }}</td>
              <td>{{ fmtBps(r.vin) }}</td>
              <td>{{ fmtBps(r.vout) }}</td>
            </tr>
            <tr v-if="!tip.rows.length"><td colspan="3" class="tip-empty">Sem tráfego neste intervalo</td></tr>
          </tbody>
          <tfoot v-if="tip.rows.length > 1 || tip.hidden">
            <tr>
              <td class="tip-label">Total<span v-if="tip.hidden" class="tip-more"> (+{{ tip.hidden }} ocultos)</span></td>
              <td>{{ fmtBps(tip.totalIn) }}</td>
              <td>{{ fmtBps(tip.totalOut) }}</td>
            </tr>
          </tfoot>
        </table>
        <div v-if="clickable && clickHint" class="tip-hint">{{ clickHint }}</div>
      </div>
    </div>

    <div v-if="showLegend && series.length" class="traffic-chart__legend">
      <span v-for="s in series" :key="s.key" class="legend-item">
        <span class="legend-dot" :style="{ background: cssColor(s.color) }" />{{ s.label }}
      </span>
    </div>
  </div>
</template>

<style scoped>
.traffic-chart { min-width: 0; }
.traffic-chart__box { position: relative; }
.traffic-chart__box.is-clickable { cursor: pointer; }
.traffic-chart__svg :deep(svg.traffic-chart-svg) {
  display: block;
  width: 100%;
  height: auto;
  background: var(--surface2);
  border-radius: 4px;
}
.traffic-chart__box.is-clickable:hover .traffic-chart__svg :deep(svg.traffic-chart-svg) { background: #ebe3d6; }

.traffic-chart__plot { position: absolute; }
.traffic-chart__plot.is-zoomable { cursor: crosshair; }
.traffic-chart__sel {
  position: absolute; top: 0; bottom: 0;
  background: rgba(15, 138, 127, 0.16);
  border-left: 1px solid var(--accent);
  border-right: 1px solid var(--accent);
  pointer-events: none;
}
.traffic-chart__sel.is-short { background: rgba(188, 72, 50, 0.12); border-color: var(--danger); }
.traffic-chart__sel-label {
  position: absolute; top: 4px; left: 50%; transform: translateX(-50%);
  padding: 1px 6px; white-space: nowrap;
  font-size: 11px; font-variant-numeric: tabular-nums; color: var(--text);
  background: var(--surface); border: 1px solid var(--border); border-radius: 4px;
}
.traffic-chart__cursor {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 1px;
  background: rgba(19, 37, 44, 0.55);
  pointer-events: none;
}

.traffic-chart__tip {
  position: absolute;
  top: 8px;
  z-index: 20;
  transform: translateX(14px);
  min-width: 220px;
  max-width: 360px;
  padding: 8px 10px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: 0 6px 18px rgba(19, 37, 44, 0.16);
  pointer-events: none;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
.traffic-chart__tip.is-flipped { transform: translateX(calc(-100% - 14px)); }

.tip-head { display: flex; align-items: baseline; gap: 8px; margin-bottom: 6px; }
.tip-mode { font-weight: 600; color: var(--text); }
.tip-when { color: var(--text-muted); }

.tip-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.tip-table th { padding: 0 0 3px 10px; font-weight: 500; font-size: 11px; color: var(--text-muted); text-align: right; border: none; }
.tip-table td { padding: 2px 0 2px 10px; text-align: right; white-space: nowrap; border: none; }
.tip-table tr:hover td { background: none; }
.tip-table td.tip-label { padding-left: 0; text-align: left; max-width: 190px; overflow: hidden; text-overflow: ellipsis; }
.tip-table tfoot td { border-top: 1px solid var(--border); padding-top: 4px; font-weight: 600; }
.tip-dot { display: inline-block; width: 9px; height: 9px; border-radius: 2px; margin-right: 6px; vertical-align: baseline; }
.tip-more { font-weight: 400; color: var(--text-muted); }
.tip-empty { text-align: left !important; color: var(--text-muted); padding-left: 0 !important; }
.tip-hint { margin-top: 6px; font-size: 11px; color: var(--text-muted); }

.traffic-chart__legend { display: flex; flex-wrap: wrap; gap: 4px 14px; margin-top: 6px; padding: 0 4px; }
.legend-item { display: inline-flex; align-items: center; gap: 5px; font-size: 11px; color: var(--text); }
.legend-dot { width: 10px; height: 10px; border-radius: 2px; flex-shrink: 0; }
</style>
