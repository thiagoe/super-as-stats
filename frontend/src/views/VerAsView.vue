<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import AppLayout from '../components/AppLayout.vue'
import TrafficChart from '../components/TrafficChart.vue'
import { countryFlag, type ChartSeries } from '../composables/chartUtils'

const route = useRoute()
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
async function loadSection(sec: SectionData, currentAsn: number) {
  sec.loading = true
  sec.error = ''
  sec.series = []
  try {
    const to = new Date()
    const from = new Date(to.getTime() - sec.hours * 3_600_000)
    sec.fromTs = from
    sec.toTs = to
    const { data } = await http.get<ASHistoryResponse>('/traffic/as-history', {
      params: { asn: currentAsn, from: from.toISOString(), to: to.toISOString() },
    })
    sec.series = data.link_series.map(toChartSeries)
    sec.bucketSecs = data.bucket_seconds ?? sec.bucketSecs
    if (!asName.value && data.as_name) asName.value = data.as_name
    if (!countryCode.value && data.country_code) countryCode.value = data.country_code
  } catch {
    sec.error = 'Erro ao carregar dados'
  } finally {
    sec.loading = false
  }
}

async function loadAll(currentAsn: number) {
  // Load daily first for immediate feedback, then the rest in background
  await loadSection(sections.value[0], currentAsn)
  sections.value.slice(1).forEach(sec => loadSection(sec, currentAsn))
}

async function doSearch() {
  const n = parseInt(searchAsn.value)
  if (!n || n < 1) { searchError.value = 'ASN inválido'; return }
  searchError.value = ''
  asn.value = n
  asName.value = null
  countryCode.value = null
  sections.value.forEach(s => { s.series = [] })
  await loadAll(n)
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
      await loadAll(n)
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
          v-for="sec in sections"
          :key="sec.id"
          class="history-section card"
        >
          <div class="history-section__title">{{ sec.label }}</div>
          <div v-if="sec.loading" class="state-msg">Carregando…</div>
          <div v-else-if="sec.error" class="error-msg">{{ sec.error }}</div>
          <div v-else class="history-section__graphs">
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
