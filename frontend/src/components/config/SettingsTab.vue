<script setup lang="ts">
import { ref, onMounted } from 'vue'
import http, { type Settings } from '../../api'
import { parseApiTime } from '../../composables/chartUtils'

interface HistoryItem {
  id: number
  key: string
  value_type: string
  value: unknown
  changed_at: string
  changed_by_user_id: number
  change_reason: string | null
}

interface CollectorHealth {
  reachable: boolean
  error?: string
  health?: {
    status: string
    packets_received?: number
    packets_dropped?: number
    queue_size?: number
    last_bucket?: string
    uptime_seconds?: number
  }
  metrics?: Record<string, unknown>
}

interface GapSummary {
  status?: string
  detail?: string
  checked_at?: string
  active_links?: number
  links_with_gaps?: number
  links_ok?: number
  alert_links?: { link_id: number; max_consecutive_missing: number; missing: string[] }[]
}

// ── settings ─────────────────────────────────────────────────────────────────
const settings = ref<Settings | null>(null)
const loading = ref(false)
const error = ref('')
const saving = ref(false)
const saveError = ref('')
const saveOk = ref(false)
const form = ref({ history_retention_days: 90 })

async function loadSettings() {
  loading.value = true
  error.value = ''
  try {
    const { data } = await http.get<Settings>('/settings')
    settings.value = data
    form.value.history_retention_days = data.history_retention_days
  } catch {
    error.value = 'Erro ao carregar configurações'
  } finally {
    loading.value = false
  }
}

async function saveSettings() {
  saving.value = true
  saveError.value = ''
  saveOk.value = false
  try {
    const { data } = await http.patch<Settings>('/settings', form.value)
    settings.value = data
    saveOk.value = true
    setTimeout(() => { saveOk.value = false }, 3000)
    loadHistory()
  } catch (e: any) {
    saveError.value = e?.response?.data?.detail ?? 'Erro ao salvar'
  } finally {
    saving.value = false
  }
}

// ── history ───────────────────────────────────────────────────────────────────
const history = ref<HistoryItem[]>([])
const historyLoading = ref(false)
const historyPage = ref(1)
const historyHasMore = ref(false)

async function loadHistory(reset = true) {
  if (reset) historyPage.value = 1
  historyLoading.value = true
  try {
    const { data } = await http.get<HistoryItem[]>('/settings/history', {
      params: { page: historyPage.value, page_size: 20 },
    })
    if (reset) {
      history.value = data
    } else {
      history.value = [...history.value, ...data]
    }
    historyHasMore.value = data.length === 20
  } catch { /* ignore */ } finally {
    historyLoading.value = false
  }
}

async function loadMoreHistory() {
  historyPage.value++
  await loadHistory(false)
}

// ── status modal ──────────────────────────────────────────────────────────────
const showStatus = ref(false)
const statusLoading = ref(false)
const collectorHealth = ref<CollectorHealth | null>(null)
const gapSummary = ref<GapSummary | null>(null)

async function openStatus() {
  showStatus.value = true
  statusLoading.value = true
  collectorHealth.value = null
  gapSummary.value = null
  try {
    const [hRes, gRes] = await Promise.all([
      http.get<CollectorHealth>('/health/collector', { baseURL: '' }).catch(() => null),
      http.get<GapSummary>('/health/gaps', { baseURL: '' }).catch(() => null),
    ])
    collectorHealth.value = hRes?.data ?? { reachable: false, error: 'Não foi possível consultar' }
    gapSummary.value = gRes?.data ?? null
  } finally {
    statusLoading.value = false
  }
}

function fmtDate(iso: string) {
  return parseApiTime(iso).toLocaleString('pt-BR')
}

function keyLabel(key: string) {
  const map: Record<string, string> = {
    history_retention_days: 'Retenção tráfego (dias)',
    collector_config_generation: 'Geração config collector',
  }
  return map[key] ?? key
}

onMounted(async () => {
  await loadSettings()
  loadHistory()
})
</script>

<template>
  <div>
    <!-- header with status button -->
    <div class="section-header">
      <span class="section-title">Retenção e sistema</span>
      <button class="btn-secondary btn-sm" @click="openStatus">Status da ingestão</button>
    </div>

    <div v-if="loading" style="color:var(--text-muted)">Carregando…</div>
    <div v-else-if="error" class="error-msg">{{ error }}</div>
    <template v-else>
      <!-- settings form -->
      <div class="card" style="max-width:560px;margin-bottom:20px">
        <p class="card-section-title">Política de retenção</p>
        <div style="margin-top:14px">
          <div class="form-group">
            <label>Retenção traffic_5m (dias)</label>
            <input v-model.number="form.history_retention_days" type="number" min="7" max="365" />
            <span class="hint">Mínimo: 7 · Máximo: 365</span>
          </div>
        </div>
        <div v-if="settings" class="info-block">
          Geração de config do collector: <strong>{{ settings.collector_config_generation }}</strong>
        </div>
        <p v-if="saveError" class="error-msg" style="margin-bottom:10px">{{ saveError }}</p>
        <p v-if="saveOk" class="ok-msg">Configurações salvas.</p>
        <button class="btn-primary" :disabled="saving" @click="saveSettings">{{ saving ? 'Salvando…' : 'Salvar configurações' }}</button>
      </div>

      <!-- history -->
      <div class="card">
        <p class="card-section-title" style="margin-bottom:12px">Histórico de alterações</p>
        <div v-if="historyLoading && history.length === 0" style="color:var(--text-muted)">Carregando…</div>
        <div v-else-if="history.length === 0" style="color:var(--text-muted);font-size:13px">Nenhuma alteração registrada.</div>
        <table v-else>
          <thead>
            <tr>
              <th>Campo</th>
              <th>Novo valor</th>
              <th>Alterado em</th>
              <th>Motivo</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in history" :key="item.id">
              <td>{{ keyLabel(item.key) }}</td>
              <td><strong>{{ String(item.value) }}</strong></td>
              <td style="white-space:nowrap;font-size:12px">{{ fmtDate(item.changed_at) }}</td>
              <td style="color:var(--text-muted);font-size:12px">{{ item.change_reason ?? '—' }}</td>
            </tr>
          </tbody>
        </table>
        <div v-if="historyHasMore" style="margin-top:10px">
          <button class="btn-secondary btn-sm" :disabled="historyLoading" @click="loadMoreHistory">
            {{ historyLoading ? 'Carregando…' : 'Carregar mais' }}
          </button>
        </div>
      </div>
    </template>

    <!-- status modal -->
    <div v-if="showStatus" class="modal-overlay" @click.self="showStatus = false">
      <div class="modal" style="width:600px">
        <p class="modal-title">Status da ingestão</p>

        <div v-if="statusLoading" style="color:var(--text-muted);padding:20px 0">Consultando…</div>
        <template v-else>
          <!-- collector -->
          <p class="status-section-title">Collector</p>
          <div v-if="!collectorHealth" style="color:var(--text-muted)">Sem dados</div>
          <template v-else>
            <div class="status-row">
              <span>Acessível</span>
              <span :class="collectorHealth.reachable ? 'badge badge-green' : 'badge badge-red'">
                {{ collectorHealth.reachable ? 'Sim' : 'Não' }}
              </span>
            </div>
            <div v-if="collectorHealth.error" class="status-row">
              <span>Erro</span><span style="color:var(--danger);font-size:12px">{{ collectorHealth.error }}</span>
            </div>
            <template v-if="collectorHealth.health">
              <div class="status-row">
                <span>Status</span>
                <span :class="collectorHealth.health.status === 'ok' ? 'badge badge-green' : 'badge badge-red'">
                  {{ collectorHealth.health.status }}
                </span>
              </div>
              <div v-if="collectorHealth.health.packets_received !== undefined" class="status-row">
                <span>Pacotes recebidos</span><span>{{ collectorHealth.health.packets_received?.toLocaleString() }}</span>
              </div>
              <div v-if="collectorHealth.health.packets_dropped !== undefined" class="status-row">
                <span>Pacotes descartados</span><span>{{ collectorHealth.health.packets_dropped?.toLocaleString() }}</span>
              </div>
              <div v-if="collectorHealth.health.queue_size !== undefined" class="status-row">
                <span>Fila atual</span><span>{{ collectorHealth.health.queue_size }}</span>
              </div>
              <div v-if="collectorHealth.health.last_bucket" class="status-row">
                <span>Último bucket</span><span style="font-size:12px">{{ fmtDate(collectorHealth.health.last_bucket) }}</span>
              </div>
              <div v-if="collectorHealth.health.uptime_seconds !== undefined" class="status-row">
                <span>Uptime</span><span>{{ Math.floor((collectorHealth.health.uptime_seconds ?? 0) / 60) }} min</span>
              </div>
            </template>
          </template>

          <!-- gaps -->
          <p class="status-section-title" style="margin-top:16px">Buckets / Gaps</p>
          <div v-if="!gapSummary" style="color:var(--text-muted)">Sem dados</div>
          <template v-else>
            <div v-if="gapSummary.status === 'no_data'" style="color:var(--text-muted);font-size:12px">
              {{ gapSummary.detail }}
            </div>
            <template v-else>
              <div v-if="gapSummary.checked_at" class="status-row">
                <span>Verificado em</span><span style="font-size:12px">{{ fmtDate(gapSummary.checked_at) }}</span>
              </div>
              <div v-if="gapSummary.links_ok !== undefined" class="status-row">
                <span>Links OK</span>
                <span class="badge badge-green">{{ gapSummary.links_ok }}</span>
              </div>
              <div v-if="gapSummary.alert_links?.length" class="status-row" style="align-items:flex-start">
                <span>Links com gaps</span>
                <div>
                  <div
                    v-for="g in gapSummary.alert_links"
                    :key="g.link_id"
                    style="font-size:12px;color:var(--danger)"
                  >
                    Link #{{ g.link_id }} — {{ g.missing.length }} buckets ausentes (máx {{ g.max_consecutive_missing }} consecutivos)
                  </div>
                </div>
              </div>
              <div v-else-if="gapSummary.alert_links?.length === 0" class="status-row">
                <span>Gaps</span><span class="badge badge-green">Nenhum</span>
              </div>
            </template>
          </template>
        </template>

        <div class="modal-actions">
          <button class="btn-secondary" @click="showStatus = false">Fechar</button>
          <button class="btn-primary btn-sm" @click="openStatus" :disabled="statusLoading">Atualizar</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
}
.section-title { font-size: 15px; font-weight: 600; }
.card-section-title { font-size: 12px; font-weight: 600; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.5px; }
.hint { font-size: 11px; color: var(--text-muted); }
.ok-msg { color: #0a6159; font-size: 12px; margin-bottom: 10px; }
.info-block {
  background: var(--surface2);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 10px 14px;
  font-size: 12px;
  color: var(--text-muted);
  margin: 10px 0 14px;
}
.status-section-title {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.5px;
  margin-bottom: 8px;
}
.status-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 5px 0;
  border-bottom: 1px solid var(--border);
  font-size: 13px;
  gap: 12px;
}
.status-row:last-child { border-bottom: none; }
.status-row > span:first-child { color: var(--text-muted); }
</style>
