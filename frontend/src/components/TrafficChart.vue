<script setup lang="ts">
import { computed, ref } from 'vue'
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
}>(), {
  width: 600,
  height: 300,
  showP95: false,
  showLegend: false,
  clickable: false,
})

const emit = defineEmits<{ select: [] }>()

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

function onMove(e: MouseEvent) {
  if (!interactive.value || !plotEl.value || !boxEl.value) return
  const r = plotEl.value.getBoundingClientRect()
  const n = model.value.timestamps.length
  const frac = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width))
  hoverIdx.value = Math.round(frac * (n - 1))
  const box = boxEl.value.getBoundingClientRect()
  tipLeft.value = e.clientX - box.left
  tipFlip.value = tipLeft.value > box.width / 2
}

function onLeave() {
  hoverIdx.value = null
}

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
  if (i === null) return null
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
        :style="plotStyle"
        @mousemove="onMove"
        @mouseleave="onLeave"
      >
        <div v-if="hoverIdx !== null" class="traffic-chart__cursor" :style="{ left: cursorPct + '%' }" />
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
