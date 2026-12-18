<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppLayout from '../components/AppLayout.vue'
import RefreshStatus from '../components/RefreshStatus.vue'
import ErrorBanner from '../components/ErrorBanner.vue'
import { useAutoRefresh } from '../composables/useAutoRefresh'
import { describeError } from '../composables/errors'
import http, { type TrafficLinkOption, type TopASItem, type TopASLinkSeries, type TopASResponse } from '../api'
import TrafficChart from '../components/TrafficChart.vue'
import { fmt, cssColor, countryFlag, rangeParams, RANGE_HOURS, RANGE_LABELS, RANGE_WINDOW_LABEL, type ChartSeries } from '../composables/chartUtils'

type Range = '24h' | '7d' | '30d' | '90d'
const RANGES: Range[] = ['24h', '7d', '30d', '90d']
const route = useRoute()
const router = useRouter()

// ── state ────────────────────────────────────────────────────────────────────
const links = ref<TrafficLinkOption[]>([])
const selectedLinkIds = ref<number[]>([])
const qRange = String(route.query.range ?? '') as Range
const range = ref<Range>(RANGES.includes(qRange) ? qRange : '24h')
const items = ref<TopASItem[]>([])
const loading = ref(false)
const error = ref('')
const sidebarOpen = ref(true)
const bucketSecs = ref(300)
const rangeFrom = ref<Date>(new Date(Date.now() - 86_400_000))
const rangeTo = ref<Date>(new Date())

// ── constants ─────────────────────────────────────────────────────────────────
const EXTERNAL_LINKS = [
  { label: 'PeeringDB', url: (asn: number) => `https://www.peeringdb.com/asn/${asn}` },
  { label: 'HE', url: (asn: number) => `http://bgp.he.net/AS${asn}` },
  { label: 'RIPEstat', url: (asn: number) => `https://stat.ripe.net/AS${asn}#tabId=at-a-glance` },
  { label: 'CIDR v4', url: (asn: number) => `http://www.cidr-report.org/cgi-bin/as-report?as=AS${asn}&view=2.0` },
  { label: 'Radar Qrator', url: (asn: number) => `https://radar.qrator.net/as${asn}/` },
]

// ── data ──────────────────────────────────────────────────────────────────────
async function loadLinks(): Promise<boolean> {
  try {
    const { data } = await http.get<TrafficLinkOption[]>('/traffic/links')
    links.value = data
    // ?links=1,3 (or "none") restores a shared/bookmarked filter
    const q = route.query.links
    if (q === 'none') selectedLinkIds.value = []
    else if (typeof q === 'string' && q) {
      const wanted = new Set(q.split(',').map(Number))
      const ids = data.filter(l => wanted.has(l.id)).map(l => l.id)
      selectedLinkIds.value = ids.length ? ids : data.map(l => l.id)
    } else selectedLinkIds.value = data.map(l => l.id)
    return true
  } catch (e) {
    error.value = describeError(e, 'a lista de links')
    return false
  }
}

let requestSeq = 0
async function loadTopAs(): Promise<boolean> {
  if (!selectedLinkIds.value.length) { items.value = []; error.value = ''; return true }
  const seq = ++requestSeq
  loading.value = true
  try {
    const rp = rangeParams(range.value)
    const params: Record<string, unknown> = { ...rp, limit: 20 }
    if (selectedLinkIds.value.length !== links.value.length) {
      params['link_ids'] = selectedLinkIds.value
    }
    const { data } = await http.get<TopASResponse>('/traffic/top-as', { params })
    if (seq !== requestSeq) return false // a newer request superseded this one
    // Swap grid + data together so old data is never drawn on a new time grid
    rangeFrom.value = new Date(rp.from)
    rangeTo.value = new Date(rp.to)
    bucketSecs.value = data.bucket_seconds ?? 300
    items.value = data.items
    error.value = ''
    return true
  } catch (e) {
    if (seq === requestSeq) error.value = describeError(e, 'o Top AS')
    return false
  } finally {
    if (seq === requestSeq) loading.value = false
  }
}

const { lastUpdated, auto, run: refresh } = useAutoRefresh(loadTopAs, 'top-as')

// ── link sidebar helpers ──────────────────────────────────────────────────────
function toggleLink(id: number) {
  if (selectedLinkIds.value.includes(id)) {
    selectedLinkIds.value = selectedLinkIds.value.filter(x => x !== id)
  } else {
    selectedLinkIds.value = [...selectedLinkIds.value, id]
  }
}

function soloLink(id: number) {
  selectedLinkIds.value = [id]
}

// ── computed ──────────────────────────────────────────────────────────────────
const selectedLinkIdSet = computed(() => new Set(selectedLinkIds.value))
const linkById = computed(() => new Map(links.value.map(l => [l.id, l])))
const selectedLinks = computed(() => links.value.filter(l => selectedLinkIdSet.value.has(l.id)))

function toChartSeries(ls: TopASLinkSeries): ChartSeries {
  const link = linkById.value.get(ls.monitored_link_id)
  return {
    key: ls.monitored_link_id,
    label: link?.description || link?.tag || ls.tag,
    color: ls.color_hex,
    buckets: ls.buckets,
  }
}

// Computed once per data/filter change — not on every re-render (e.g. sidebar toggle)
const seriesByAsn = computed(() => {
  const m = new Map<number, ChartSeries[]>()
  for (const item of items.value) {
    m.set(item.asn, item.link_series
      .filter(ls => selectedLinkIdSet.value.has(ls.monitored_link_id))
      .map(toChartSeries))
  }
  return m
})

function verAsUrl(asn: number) {
  return `/ver-as?asn=${asn}`
}

function openAs(asn: number) {
  window.open(verAsUrl(asn), '_blank', 'noopener')
}

const windowLabel = computed(() => RANGE_WINDOW_LABEL[range.value])

function syncUrl() {
  const query: Record<string, string> = {}
  if (range.value !== '24h') query.range = range.value
  if (links.value.length && selectedLinkIds.value.length !== links.value.length) {
    query.links = selectedLinkIds.value.length ? [...selectedLinkIds.value].sort((a, b) => a - b).join(',') : 'none'
  }
  router.replace({ query })
}

let ready = false
watch([range, selectedLinkIds], () => {
  if (!ready) return
  syncUrl()
  refresh()
}, { deep: true })

onMounted(async () => {
  if (await loadLinks()) await refresh()
  ready = true
})
</script>

<template>
  <AppLayout>
    <div class="page-header topas-header">
      <div class="header-left">
        <button class="sidebar-toggle" :class="{ 'is-open': sidebarOpen }" @click="sidebarOpen = !sidebarOpen" title="Ocultar/mostrar filtro de links">
          <span class="toggle-bar" /><span class="toggle-bar" /><span class="toggle-bar" />
        </button>
        <span class="page-title">Top AS</span>
        <span class="window-label">({{ windowLabel }})</span>
        <span class="feed-hint">⬆ entrada &nbsp; ⬇ saída</span>
      </div>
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

    <div class="topas-layout">
      <!-- sidebar -->
      <aside class="link-sidebar" :class="{ 'sidebar-collapsed': !sidebarOpen }">
        <p class="sidebar-title">Links monitorados</p>
        <div class="sidebar-count">{{ selectedLinkIds.length }}/{{ links.length }} no filtro</div>
        <div class="sidebar-actions">
          <button class="ghost-btn" @click="selectedLinkIds = links.map(l => l.id)">todos</button>
          <button class="ghost-btn" @click="selectedLinkIds = []">nenhum</button>
        </div>
        <label
          v-for="l in links"
          :key="l.id"
          class="link-item"
          :class="{ 'is-off': !selectedLinkIds.includes(l.id) }"
        >
          <input
            type="checkbox"
            :checked="selectedLinkIds.includes(l.id)"
            @change="toggleLink(l.id)"
          />
          <span class="link-dot" :style="{ background: cssColor(l.color_hex) }" />
          <span class="link-tag" :title="l.description || l.tag">{{ l.description || l.tag }}</span>
          <button
            type="button"
            class="link-solo"
            :title="`Mostrar somente ${l.description || l.tag}`"
            @click.prevent.stop="soloLink(l.id)"
          >só</button>
        </label>
      </aside>

      <!-- feed -->
      <div class="topas-feed">
        <div v-if="!sidebarOpen && selectedLinks.length" class="links-legend" aria-label="Legenda dos links">
          <span v-for="l in selectedLinks" :key="l.id" class="links-legend__item">
            <span class="link-dot" :style="{ background: cssColor(l.color_hex) }" />{{ l.description || l.tag }}
          </span>
        </div>

        <ErrorBanner v-if="error" :message="error" :stale="items.length > 0" @retry="refresh" />
        <div v-if="selectedLinkIds.length === 0 && links.length" class="state-msg">Nenhum link selecionado. Marque ao menos um link no filtro ao lado.</div>
        <div v-else-if="loading && !items.length" class="state-msg">Carregando…</div>
        <div v-else-if="!error && !loading && items.length === 0" class="state-msg">Sem dados para o período selecionado.</div>

        <div v-if="selectedLinkIds.length" class="feed-items" :class="{ 'is-stale': loading && items.length }">

        <article
          v-for="(item, idx) in items"
          :key="item.asn"
          class="as-entry"
        >
          <!-- left: meta -->
          <div class="as-entry__meta">
            <div class="as-entry__rank">#{{ idx + 1 }}</div>
            <div class="as-entry__title">
              <span class="as-flag">{{ countryFlag(item.country_code) }}</span>
              <a class="as-entry__asn" :href="verAsUrl(item.asn)" target="_blank" rel="noreferrer" title="Abrir histórico deste AS em nova aba"><strong>AS{{ item.asn }}</strong></a>
              <span v-if="item.as_name" class="as-name-text">{{ item.as_name }}</span>
            </div>
            <div class="as-entry__stat">v4 {{ fmt(item.bytes_v4_in) }} ↑ {{ fmt(item.bytes_v4_out) }} ↓</div>
            <div class="as-entry__stat">v6 {{ fmt(item.bytes_v6_in) }} ↑ {{ fmt(item.bytes_v6_out) }} ↓</div>
            <div class="as-entry__external">
              <a
                v-for="ext in EXTERNAL_LINKS"
                :key="ext.label"
                :href="ext.url(item.asn)"
                target="_blank"
                rel="noreferrer"
              >{{ ext.label }}</a>
            </div>
          </div>

          <!-- right: charts -->
          <div class="as-entry__charts">
            <TrafficChart
              v-for="m in (['ipv4', 'ipv6'] as const)"
              :key="m"
              class="as-entry__chart"
              :series="seriesByAsn.get(item.asn) ?? []"
              :mode="m"
              :title="m === 'ipv4' ? 'IPv4' : 'IPv6'"
              :bucket-secs="bucketSecs"
              :hours="RANGE_HOURS[range]"
              :from-ts="rangeFrom"
              :to-ts="rangeTo"
              :height="300"
              clickable
              click-hint="Clique para abrir o histórico deste AS"
              @select="openAs(item.asn)"
            />
          </div>
        </article>
        </div>
      </div>
    </div>
  </AppLayout>
</template>

<style scoped>
/* ── page header override ── */
.topas-header { margin-bottom: 12px; }
.header-left { display: flex; align-items: center; gap: 10px; }
.window-label { font-size: 13px; font-weight: 400; color: var(--text-muted); }
.feed-hint { font-size: 11px; color: var(--text-muted); margin-left: 4px; }

/* ── sidebar toggle button ── */
.sidebar-toggle {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 3px;
  width: 28px;
  height: 28px;
  padding: 5px 5px;
  background: var(--surface2);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  cursor: pointer;
  flex-shrink: 0;
  transition: background 0.15s, border-color 0.15s;
}
.sidebar-toggle:hover { background: var(--border); }
.sidebar-toggle.is-open { background: var(--surface2); }
.toggle-bar {
  display: block;
  width: 100%;
  height: 2px;
  background: var(--text-muted);
  border-radius: 1px;
  transition: background 0.15s;
}
.sidebar-toggle:hover .toggle-bar { background: var(--text); }

/* ── layout ── */
.topas-layout { display: flex; gap: 16px; align-items: flex-start; }

/* ── sidebar ── */
.link-sidebar {
  width: 190px;
  flex-shrink: 0;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 12px;
  position: sticky;
  top: 16px;
  overflow: hidden;
  transition: width 0.22s ease, padding 0.22s ease, opacity 0.18s ease, border-color 0.22s ease;
}
.link-sidebar.sidebar-collapsed {
  width: 0;
  padding-left: 0;
  padding-right: 0;
  opacity: 0;
  border-color: transparent;
  pointer-events: none;
}
.sidebar-title { font-size: 11px; font-weight: 600; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 4px; white-space: nowrap; }
.sidebar-count { font-size: 11px; color: var(--text-muted); margin-bottom: 8px; white-space: nowrap; }
.sidebar-actions { display: flex; gap: 8px; margin-bottom: 10px; border-bottom: 1px solid var(--border); padding-bottom: 10px; }
.ghost-btn { background: none; border: none; color: var(--accent); font-size: 11px; cursor: pointer; padding: 0; white-space: nowrap; }
.ghost-btn:hover { text-decoration: underline; }

.link-item { display: flex; align-items: center; gap: 6px; padding: 4px 0; cursor: pointer; font-size: 12px; white-space: nowrap; }
.link-item.is-off .link-tag { color: var(--text-muted); }
.link-dot { width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0; }
.link-tag { flex: 1; overflow: hidden; text-overflow: ellipsis; }
.link-solo { flex-shrink: 0; padding: 0 4px; font-size: 11px; background: none; color: var(--accent); border-radius: 3px; opacity: 0; transition: opacity 0.15s; }
.link-item:hover .link-solo, .link-solo:focus-visible { opacity: 1; }
.link-solo:hover { text-decoration: underline; }

/* ── header right ── */
.header-right { display: flex; align-items: center; gap: 16px; }

/* ── feed ── */
.feed-items { transition: opacity 0.2s ease-out; }
.feed-items.is-stale { opacity: 0.55; pointer-events: none; }
.topas-feed { flex: 1; min-width: 0; }
.state-msg { text-align: center; color: var(--text-muted); padding: 60px 0; }

/* ── range tabs ── */
.range-tabs { display: flex; gap: 4px; }
.range-btn { padding: 5px 12px; font-size: 12px; background: var(--surface2); color: var(--text-muted); border: 1px solid var(--border); border-radius: var(--radius); cursor: pointer; transition: background 0.15s, color 0.15s; }
.range-btn:hover { color: var(--text); background: var(--border); }
.range-btn.active { background: var(--accent); color: #fff; border-color: var(--accent); }

/* ── entry ── */
.as-entry {
  display: flex;
  gap: 12px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 10px 12px;
  margin-bottom: 6px;
  align-items: flex-start;
}
.as-entry__meta { width: 164px; flex-shrink: 0; }
.as-entry__rank { font-size: 11px; color: var(--text-muted); margin-bottom: 2px; }
.as-entry__title { font-size: 12px; font-weight: 600; margin-bottom: 3px; line-height: 1.35; }
.as-flag { font-size: 13px; margin-right: 3px; }
.as-name-text { display: block; font-size: 11px; font-weight: 400; color: var(--text-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.as-entry__stat { font-size: 11px; color: var(--text-muted); margin-bottom: 1px; white-space: nowrap; font-variant-numeric: tabular-nums; }
.as-entry__external { margin-top: 6px; font-size: 11px; line-height: 1.7; display: flex; flex-wrap: wrap; column-gap: 8px; }
.as-entry__external a { color: var(--accent); }
.as-entry__external a:hover { color: var(--accent-hover); text-decoration: underline; }


/* ── charts ── */
.as-entry__charts { flex: 1; display: flex; gap: 8px; min-width: 0; }
.as-entry__chart { flex: 1; min-width: 0; }
.as-entry__asn { color: var(--text); }
.as-entry__asn:hover { color: var(--accent); text-decoration: underline; }

/* ── legend strip (sidebar collapsed) ── */
.links-legend { display: flex; flex-wrap: wrap; gap: 4px 16px; padding: 8px 12px; margin-bottom: 6px; background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); }
.links-legend__item { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; }

</style>
