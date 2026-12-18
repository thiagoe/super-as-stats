<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import AppLayout from '../components/AppLayout.vue'
import http, { type TrafficLinkOption, type TopASItem, type TopASLinkSeries, type TopASResponse } from '../api'
import { fmt, fmtBps, hexToRgba, countryFlag, buildStackedSVG, rangeParams, RANGE_HOURS, RANGE_LABELS, RANGE_WINDOW_LABEL } from '../composables/chartUtils'

// ── state ────────────────────────────────────────────────────────────────────
const links = ref<TrafficLinkOption[]>([])
const selectedLinkIds = ref<number[]>([])
const range = ref<'24h' | '7d' | '30d' | '90d'>('24h')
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
async function loadLinks() {
  const { data } = await http.get<TrafficLinkOption[]>('/traffic/links')
  links.value = data
  selectedLinkIds.value = data.map(l => l.id)
}

async function loadTopAs() {
  if (!selectedLinkIds.value.length) { items.value = []; return }
  loading.value = true
  error.value = ''
  try {
    const rp = rangeParams(range.value)
    rangeFrom.value = new Date(rp.from)
    rangeTo.value = new Date(rp.to)
    const params: Record<string, unknown> = { ...rp, limit: 20 }
    if (selectedLinkIds.value.length !== links.value.length) {
      params['link_ids'] = selectedLinkIds.value
    }
    const { data } = await http.get<TopASResponse>('/traffic/top-as', { params })
    items.value = data.items
    bucketSecs.value = data.bucket_seconds ?? 300
  } catch {
    error.value = 'Erro ao carregar dados'
  } finally {
    loading.value = false
  }
}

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

function filteredSeries(item: TopASItem): TopASLinkSeries[] {
  return item.link_series.filter(ls => selectedLinkIdSet.value.has(ls.monitored_link_id))
}

function asnLabel(item: TopASItem) {
  return item.as_name ? `AS${item.asn}: ${item.as_name}` : `AS${item.asn}`
}

const windowLabel = computed(() => RANGE_WINDOW_LABEL[range.value])

watch([range, selectedLinkIds], loadTopAs, { deep: true })

onMounted(async () => {
  await loadLinks()
  await loadTopAs()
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
          <span class="link-dot" :style="{ background: '#' + l.color_hex }" />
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

        <div v-if="loading" class="state-msg">Carregando…</div>
        <div v-else-if="error" class="error-msg" style="padding:20px">{{ error }}</div>
        <div v-else-if="selectedLinkIds.length === 0" class="state-msg">Nenhum link selecionado. Marque ao menos um link no filtro ao lado.</div>
        <div v-else-if="items.length === 0" class="state-msg">Sem dados para o período selecionado.</div>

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
              <strong>AS{{ item.asn }}</strong>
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
            <a
              class="as-chart-link"
              :href="`/ver-as?asn=${item.asn}`"
              target="_blank"
              rel="noreferrer"
              title="Ver histórico deste AS"
            >
              <div
                class="as-chart-wrap"
                v-html="buildStackedSVG(filteredSeries(item), 'ipv4', 'IPv4', bucketSecs, RANGE_HOURS[range], 300, false, false, rangeFrom, rangeTo)"
              />
            </a>
            <a
              class="as-chart-link"
              :href="`/ver-as?asn=${item.asn}`"
              target="_blank"
              rel="noreferrer"
              title="Ver histórico deste AS"
            >
              <div
                class="as-chart-wrap"
                v-html="buildStackedSVG(filteredSeries(item), 'ipv6', 'IPv6', bucketSecs, RANGE_HOURS[range], 300, false, false, rangeFrom, rangeTo)"
              />
            </a>
          </div>
        </article>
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

/* ── feed ── */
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
.as-chart-link { flex: 1; min-width: 0; display: block; cursor: pointer; }
.as-chart-wrap { width: 100%; }
.as-chart-wrap :deep(svg.as-chart) { width: 100%; height: auto; min-height: 120px; display: block; background: var(--surface2); border-radius: 4px; }
.as-chart-link:hover .as-chart-wrap :deep(svg.as-chart) { background: #e8e0d3; }

</style>
