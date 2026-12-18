<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppLayout from '../components/AppLayout.vue'
import RefreshStatus from '../components/RefreshStatus.vue'
import ErrorBanner from '../components/ErrorBanner.vue'
import { useAutoRefresh } from '../composables/useAutoRefresh'
import { describeError } from '../composables/errors'
import { rangeLabel, rangeToQuery, validateCustom } from '../composables/timeRange'
import TrafficChart from '../components/TrafficChart.vue'
import { countryFlag, type ChartSeries } from '../composables/chartUtils'

const route = useRoute()
const router = useRouter()
import http, { type TrafficLinkOption, type ASHistoryLinkSeries, type ASHistoryResponse } from '../api'

// ── state ─────────────────────────────────────────────────────────────────────
const searchAsn = ref('')
const asn = ref<number | null>(null)
const asName = ref<string | null>(null)
const countryCode = ref<string | null>(null)
const searchError = ref('')
const links = ref<TrafficLinkOption[]>([])
const sidebarOpen = ref(true)

interface SectionData {
  id: string
  label: string
  hours: number
  series: ChartSeries[]
  bucketSecs: number
  fromTs: Date
  toTs: Date
  loading: boolean
  error: string
  /** Custom (zoomed) window; absent for the rolling Diário/Semanal/… blocks */
  fixed?: { from: Date; to: Date }
}

const _now = new Date()
const sections = ref<SectionData[]>([
  { id: 'daily',   label: 'Diário',  hours: 24,   series: [], bucketSecs: 300,   fromTs: new Date(_now.getTime() - 24*3_600_000),   toTs: new Date(_now), loading: false, error: '' },
  { id: 'weekly',  label: 'Semanal', hours: 168,  series: [], bucketSecs: 3600,  fromTs: new Date(_now.getTime() - 168*3_600_000),  toTs: new Date(_now), loading: false, error: '' },
  { id: 'monthly', label: 'Mensal',  hours: 720,  series: [], bucketSecs: 14400, fromTs: new Date(_now.getTime() - 720*3_600_000),  toTs: new Date(_now), loading: false, error: '' },
  { id: 'yearly',  label: 'Anual',   hours: 8760, series: [], bucketSecs: 86400, fromTs: new Date(_now.getTime() - 8760*3_600_000), toTs: new Date(_now), loading: false, error: '' },
])

const EXTERNAL_LINKS = [
  { label: 'PeeringDB',    url: (n: number) => `https://www.peeringdb.com/asn/${n}` },
  { label: 'HE BGP',       url: (n: number) => `http://bgp.he.net/AS${n}` },
  { label: 'RIPEstat',     url: (n: number) => `https://stat.ripe.net/AS${n}#tabId=at-a-glance` },
  { label: 'CIDR v4',      url: (n: number) => `http://www.cidr-report.org/cgi-bin/as-report?as=AS${n}&view=2.0` },
  { label: 'CIDR v6',      url: (n: number) => `http://www.cidr-report.org/cgi-bin/as-report?as=AS${n}&view=2.0&v=6` },
  { label: 'Radar Qrator', url: (n: number) => `https://radar.qrator.net/as${n}/` },
]

function toChartSeries(ls: ASHistoryLinkSeries): ChartSeries {
  const link = links.value.find(l => l.id === ls.monitored_link_id)
  return {
    key: ls.monitored_link_id,
    label: link?.description || link?.tag || ls.tag,
    color: ls.color_hex,
    buckets: ls.buckets,
  }
}

// ── data loading ──────────────────────────────────────────────────────────────
async function loadSection(sec: SectionData, currentAsn: number): Promise<boolean> {
  sec.loading = true
  try {
    const to = sec.fixed ? sec.fixed.to : new Date()
    const from = sec.fixed ? sec.fixed.from : new Date(to.getTime() - sec.hours * 3_600_000)
    const { data } = await http.get<ASHistoryResponse>('/traffic/as-history', {
      params: { asn: currentAsn, from: from.toISOString(), to: to.toISOString() },
    })
    if (asn.value !== currentAsn) return false // user searched another AS meanwhile
    // Swap grid + data together so old data is never drawn on a new time grid
    sec.fromTs = from
    sec.toTs = to
    sec.bucketSecs = data.bucket_seconds ?? sec.bucketSecs
    sec.series = data.link_series.map(toChartSeries)
    sec.error = ''
    if (!asName.value && data.as_name) asName.value = data.as_name
    if (!countryCode.value && data.country_code) countryCode.value = data.country_code
    return true
  } catch (e) {
    if (asn.value === currentAsn) sec.error = describeError(e, `o histórico ${sec.label.toLowerCase()}`)
    return false
  } finally {
    if (asn.value === currentAsn) sec.loading = false
  }
}

// ── zoomed window ("Intervalo selecionado") ──────────────────────────────────
const customSection = ref<SectionData | null>(null)
const allSections = computed(() => (customSection.value ? [customSection.value, ...sections.value] : sections.value))

function makeCustom(from: Date, to: Date): SectionData {
  return {
    id: 'custom',
    label: `Intervalo selecionado · ${rangeLabel({ kind: 'custom', from, to })}`,
    hours: (to.getTime() - from.getTime()) / 3_600_000,
    series: [], bucketSecs: 300, fromTs: from, toTs: to,
    loading: false, error: '',
    fixed: { from, to },
  }
}

function syncUrl() {
  if (asn.value === null) return
  const c = customSection.value?.fixed
  router.replace({ query: { asn: String(asn.value), ...(c ? rangeToQuery({ kind: 'custom', ...c }) : {}) } })
}

async function zoomTo(from: Date, to: Date) {
  customSection.value = makeCustom(from, to)
  syncUrl()
  window.scrollTo({ top: 0, behavior: 'smooth' })
  if (asn.value !== null) await loadSection(customSection.value, asn.value)
}

function closeCustom() {
  customSection.value = null
  syncUrl()
}

async function loadAll(): Promise<boolean> {
  const currentAsn = asn.value
  if (currentAsn === null) return false
  // Selected window / daily first for immediate feedback, the rest in parallel after it
  const [first, ...others] = allSections.value
  const firstOk = await loadSection(first, currentAsn)
  const rest = await Promise.all(others.map(sec => loadSection(sec, currentAsn)))
  return firstOk || rest.some(Boolean)
}

const { lastUpdated, auto, run: refresh } = useAutoRefresh(loadAll, 'ver-as')
const anyLoading = computed(() => allSections.value.some(s => s.loading))

async function doSearch() {
  const n = parseInt(searchAsn.value)
  if (!n || n < 1) { searchError.value = 'ASN inválido'; return }
  searchError.value = ''
  asn.value = n
  asName.value = null
  countryCode.value = null
  lastUpdated.value = null
  sections.value.forEach(s => { s.series = []; s.error = '' })
  if (customSection.value?.fixed) customSection.value = makeCustom(customSection.value.fixed.from, customSection.value.fixed.to)
  syncUrl()
  await refresh()
}

onMounted(async () => {
  try {
    const { data } = await http.get<TrafficLinkOption[]>('/traffic/links')
    links.value = data
  } catch { /* non-critical */ }

  const qAsn = route.query.asn
  if (qAsn) {
    const n = parseInt(String(qAsn))
    if (n > 0) {
      searchAsn.value = String(n)
      asn.value = n
      const qf = typeof route.query.from === 'string' ? new Date(route.query.from) : null
      const qt = typeof route.query.to === 'string' ? new Date(route.query.to) : null
      if (qf && qt && validateCustom(qf, qt) === null) customSection.value = makeCustom(qf, qt)
      await refresh()
    }
  }
})
</script>

<template>
  <AppLayout>
    <div class="page-header veras-header">
      <div class="header-left">
        <button
          v-if="asn !== null"
          class="sidebar-toggle"
          :class="{ 'is-open': sidebarOpen }"
          @click="sidebarOpen = !sidebarOpen"
          title="Mostrar/ocultar detalhes do AS"
        >
          <span class="toggle-bar" /><span class="toggle-bar" /><span class="toggle-bar" />
        </button>
        <span class="page-title">Ver AS</span>
      </div>

      <!-- search form inline in header -->
      <form class="header-search-form" @submit.prevent="doSearch">
        <label class="header-search-label" for="asn-input">AS:</label>
        <input
          id="asn-input"
          v-model="searchAsn"
          class="header-search-input"
          type="number"
          min="1"
          placeholder="ex: 15169"
          autocomplete="off"
        />
        <button type="submit" class="btn-primary btn-sm">Buscar</button>
        <span v-if="searchError" class="search-error-inline">{{ searchError }}</span>
      </form>

      <RefreshStatus
        v-if="asn !== null"
        v-model:auto="auto"
        class="veras-refresh"
        :last-updated="lastUpdated"
        :loading="anyLoading"
        @refresh="refresh"
      />
    </div>

    <!-- detail layout -->
    <div v-if="asn !== null" class="veras-layout">

      <!-- AS sidebar -->
      <aside class="as-sidebar" :class="{ 'sidebar-collapsed': !sidebarOpen }">
        <div class="sidebar-inner">
          <div class="as-ident">
            <span v-if="countryFlag(countryCode)" class="as-flag">{{ countryFlag(countryCode) }}</span>
            <div class="as-ident-text">
              <div class="as-number">AS{{ asn }}</div>
              <div v-if="asName" class="as-descr">{{ asName }}</div>
              <div v-else class="as-descr as-descr--loading">carregando…</div>
            </div>
          </div>

          <div class="sidebar-divider" />

          <div class="sidebar-section-title">Referências</div>
          <a
            v-for="ext in EXTERNAL_LINKS"
            :key="ext.label"
            class="sidebar-ext-link"
            :href="ext.url(asn)"
            target="_blank"
            rel="noreferrer"
          >{{ ext.label }} ↗</a>
        </div>
      </aside>

      <!-- sections -->
      <div class="veras-sections">
        <section
          v-for="sec in allSections"
          :key="sec.id"
          class="history-section card"
          :class="{ 'is-custom': sec.fixed }"
        >
          <div class="history-section__head">
            <div class="history-section__title">{{ sec.label }}</div>
            <button v-if="sec.fixed" type="button" class="btn-secondary btn-sm" @click="closeCustom">Fechar</button>
          </div>
          <ErrorBanner v-if="sec.error && !sec.loading" :message="sec.error" :stale="sec.series.length > 0" @retry="asn !== null && loadSection(sec, asn)" />
          <div v-if="sec.loading && !sec.series.length" class="state-msg">Carregando…</div>
          <div v-else-if="sec.series.length || !sec.error" class="history-section__graphs" :class="{ 'is-stale': sec.loading }">
            <TrafficChart
              v-for="m in (['ipv4', 'ipv6'] as const)"
              :key="m"
              :series="sec.series"
              :mode="m"
              :title="m === 'ipv4' ? 'IPv4' : 'IPv6'"
              :bucket-secs="sec.bucketSecs"
              :hours="sec.hours"
              :from-ts="sec.fromTs"
              :to-ts="sec.toTs"
              :height="220"
              show-p95
              show-legend
              zoomable
              @zoom="zoomTo"
            />
          </div>
        </section>
      </div>
    </div>

    <!-- empty state before first search -->
    <div v-else class="veras-empty">
      <p>Digite um número de AS e clique em <strong>Buscar</strong>.</p>
    </div>
  </AppLayout>
</template>

<style scoped>
/* ── header ── */
.veras-header { margin-bottom: 12px; position: relative; display: flex; align-items: center; }
.header-left { display: flex; align-items: center; gap: 10px; }
.veras-refresh { margin-left: auto; }
.history-section__graphs { transition: opacity 0.2s ease-out; }
.history-section__graphs.is-stale { opacity: 0.55; }

.header-search-form {
  position: absolute;
  left: 50%;
  transform: translateX(-50%);
  display: flex;
  align-items: center;
  gap: 10px;
}
.header-search-label { font-size: 15px; font-weight: 600; color: var(--text-muted); }
.header-search-input {
  width: 200px;
  padding: 7px 14px;
  background: var(--surface2);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  color: var(--text);
  font-size: 15px;
}
.header-search-input:focus { outline: none; border-color: var(--accent); }
.btn-sm { padding: 7px 16px; font-size: 14px; }
.search-error-inline { font-size: 12px; color: var(--danger); }

/* ── sidebar toggle ── */
.sidebar-toggle {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 3px;
  width: 28px;
  height: 28px;
  padding: 5px;
  background: var(--surface2);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  cursor: pointer;
  flex-shrink: 0;
  transition: background 0.15s;
}
.sidebar-toggle:hover { background: var(--border); }
.toggle-bar { display: block; width: 100%; height: 2px; background: var(--text-muted); border-radius: 1px; transition: background 0.15s; }
.sidebar-toggle:hover .toggle-bar { background: var(--text); }

/* ── layout ── */
.veras-layout { display: flex; gap: 16px; align-items: flex-start; }

/* ── AS sidebar ── */
.as-sidebar {
  width: 180px;
  flex-shrink: 0;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  position: sticky;
  top: 16px;
  overflow: hidden;
  transition: width 0.22s ease, opacity 0.18s ease, border-color 0.22s ease;
}
.as-sidebar.sidebar-collapsed {
  width: 0;
  opacity: 0;
  border-color: transparent;
  pointer-events: none;
}
.sidebar-inner { padding: 14px 12px; width: 180px; }

.as-ident { display: flex; align-items: flex-start; gap: 8px; margin-bottom: 12px; }
.as-flag { font-size: 22px; line-height: 1; flex-shrink: 0; margin-top: 2px; }
.as-ident-text { min-width: 0; }
.as-number { font-size: 15px; font-weight: 700; color: var(--text); white-space: nowrap; }
.as-descr { font-size: 11px; color: var(--text-muted); margin-top: 2px; line-height: 1.4; word-break: break-word; }
.as-descr--loading { font-style: italic; }

.sidebar-divider { border: none; border-top: 1px solid var(--border); margin: 10px 0; }
.sidebar-section-title { font-size: 11px; font-weight: 600; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 6px; white-space: nowrap; }

.sidebar-ext-link {
  display: block;
  padding: 4px 0;
  font-size: 12px;
  color: var(--accent);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.sidebar-ext-link:hover { color: var(--accent-hover); text-decoration: underline; }

/* ── sections ── */
.veras-sections { flex: 1; min-width: 0; }

.history-section { margin-bottom: 16px; padding: 16px; }
.history-section.is-custom { border-color: rgba(15, 138, 127, 0.45); }
.history-section__head { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 12px; }
.history-section__head .history-section__title { margin-bottom: 0; }
.history-section__title {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.5px;
  margin-bottom: 12px;
}
.history-section__graphs {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
}
/* ── misc ── */
.state-msg { text-align: center; color: var(--text-muted); padding: 30px 0; }
.veras-empty { text-align: center; color: var(--text-muted); padding: 60px 0; font-size: 13px; }
</style>
