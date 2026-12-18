<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppLayout from '../components/AppLayout.vue'
import RefreshStatus from '../components/RefreshStatus.vue'
import ErrorBanner from '../components/ErrorBanner.vue'
import { useAutoRefresh } from '../composables/useAutoRefresh'
import { describeError } from '../composables/errors'
import TrafficChart from '../components/TrafficChart.vue'
import http, { type LinkUsageResponse, type LinkUsageLinkItem } from '../api'
import { cssColor, rangeParams, RANGE_HOURS, RANGE_LABELS, RANGE_WINDOW_LABEL, type ChartSeries } from '../composables/chartUtils'

// ── AS palette: first 10 match mock-ui, extended so colours rarely repeat ──────
const AS_PALETTE = [
  '#1F77B4', '#9BD36A', '#FF9C9C', '#F9B35A', '#C4A1D8',
  '#8DB7D6', '#58A63A', '#E53935', '#F28C18', '#7E57C2',
  '#17BECF', '#BCBD22', '#8C564B', '#E377C2', '#2E7D6B', '#C2185B',
]

type Range = '24h' | '7d' | '30d' | '90d'
const RANGES: Range[] = ['24h', '7d', '30d', '90d']
const route = useRoute()
const router = useRouter()

// ── state ─────────────────────────────────────────────────────────────────────
const qRange = String(route.query.range ?? '') as Range
const range = ref<Range>(RANGES.includes(qRange) ? qRange : '24h')
const data = ref<LinkUsageLinkItem[]>([])
const loading = ref(false)
const error = ref('')
const bucketSecs = ref(300)
const rangeFrom = ref<Date>(new Date(Date.now() - 86_400_000))
const rangeTo = ref<Date>(new Date())

// ── data ──────────────────────────────────────────────────────────────────────
let requestSeq = 0
async function loadUsage(): Promise<boolean> {
  const seq = ++requestSeq
  loading.value = true
  try {
    const rp = rangeParams(range.value)
    const { data: d } = await http.get<LinkUsageResponse>('/traffic/link-usage', {
      params: { ...rp, limit: 10 },
    })
    if (seq !== requestSeq) return false
    // Swap grid + data together so old data is never drawn on a new time grid
    rangeFrom.value = new Date(rp.from)
    rangeTo.value = new Date(rp.to)
    bucketSecs.value = d.bucket_seconds ?? 300
    data.value = d.links
    error.value = ''
    return true
  } catch (e) {
    if (seq === requestSeq) error.value = describeError(e, 'o uso dos links')
    return false
  } finally {
    if (seq === requestSeq) loading.value = false
  }
}

const { lastUpdated, auto, run: refresh } = useAutoRefresh(loadUsage, 'uso-do-link')

watch(range, r => {
  router.replace({ query: r === '24h' ? {} : { range: r } })
  refresh()
})
onMounted(refresh)

// Some AS names already start with "AS<n> - " (asinfo.txt); avoid "AS1 AS1 - X"
function asLabel(asn: number, name: string | null): string {
  if (!name) return `AS${asn}`
  const clean = name.replace(new RegExp(`^AS${asn}\\s*[-:]?\\s*`, 'i'), '')
  return clean ? `AS${asn} ${clean}` : `AS${asn}`
}

// ── panels ────────────────────────────────────────────────────────────────────
// Each AS keeps one colour across all panels when possible; within a panel the
// colours are always distinct (falls back to the next free palette slot).
const panels = computed(() => {
  const globalIdx = new Map<number, number>()
  let next = 0
  for (const link of data.value) {
    for (const item of link.items) {
      if (!globalIdx.has(item.asn)) globalIdx.set(item.asn, next++ % AS_PALETTE.length)
    }
  }
  return data.value.map(link => {
    const used = new Set<number>()
    const series: ChartSeries[] = link.items.map(item => {
      let idx = globalIdx.get(item.asn) ?? 0
      for (let k = 0; k < AS_PALETTE.length && used.has(idx); k++) idx = (idx + 1) % AS_PALETTE.length
      used.add(idx)
      return {
        key: item.asn,
        label: asLabel(item.asn, item.as_name),
        color: AS_PALETTE[idx],
        buckets: item.series,
      }
    })
    return { link, series }
  })
})
</script>

<template>
  <AppLayout>
    <div class="page-header">
      <span class="page-title">Uso do link</span>
      <div class="header-right">
      <RefreshStatus v-model:auto="auto" :last-updated="lastUpdated" :loading="loading" @refresh="refresh" />
      <div class="range-tabs">
        <button
          v-for="r in RANGES"
          :key="r"
          class="range-btn"
          :class="{ active: range === r }"
          @click="range = r"
        >{{ RANGE_LABELS[r] }}</button>
      </div>
      </div>
    </div>

    <div class="usage-feed">
        <div class="feed-titlebar">
          <h3>Top 10 AS — por uso do link <span>({{ RANGE_WINDOW_LABEL[range] }})</span></h3>
          <span class="feed-hint">⬆ Tráfego de entrada &nbsp; ⬇ Tráfego de saída</span>
        </div>

        <ErrorBanner v-if="error" :message="error" :stale="data.length > 0" @retry="refresh" />
        <div v-if="loading && !data.length" class="state-msg">Carregando…</div>
        <div v-else-if="!error && !loading && data.length === 0" class="state-msg">Sem dados para o período selecionado.</div>

        <div class="feed-items" :class="{ 'is-stale': loading && data.length }">

        <article
          v-for="p in panels"
          :key="p.link.monitored_link_id"
          class="link-panel card"
        >
          <div class="link-panel__heading">
            <span class="link-panel__dot" :style="{ background: cssColor(p.link.color_hex) }" />
            <span>{{ p.link.description || p.link.tag }}</span>
          </div>

          <div class="link-panel__graphs">
            <TrafficChart
              v-for="m in (['ipv4', 'ipv6'] as const)"
              :key="m"
              :series="p.series"
              :mode="m"
              :title="m === 'ipv4' ? 'IPv4' : 'IPv6'"
              :bucket-secs="bucketSecs"
              :hours="RANGE_HOURS[range]"
              :from-ts="rangeFrom"
              :to-ts="rangeTo"
              :width="760"
              :height="320"
            />
          </div>

          <div v-if="p.series.length" class="as-legend">
            <div v-for="sr in p.series" :key="sr.key" class="as-legend__item">
              <span class="as-legend__dot" :style="{ background: cssColor(sr.color) }" />
              <span class="as-legend__text" :title="sr.label">{{ sr.label }}</span>
            </div>
          </div>
        </article>
        </div>
    </div>
  </AppLayout>
</template>

<style scoped>
/* header right */
.header-right { display: flex; align-items: center; gap: 16px; }

/* feed */
.feed-items { transition: opacity 0.2s ease-out; }
.feed-items.is-stale { opacity: 0.55; pointer-events: none; }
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

/* legend below both charts — shared, 5 columns */
.as-legend {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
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
