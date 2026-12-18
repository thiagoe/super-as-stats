<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import axios from 'axios'
import { parseApiTime } from '../composables/chartUtils'

interface CollectorHealth {
  reachable: boolean
  health: { status?: string; last_bucket_persisted?: string | null; packets_received?: number; active_links?: number } | null
}
interface GapSummary {
  status?: string
  links_with_gaps?: number
  active_links?: number
}

const POLL_MS = 60_000
// Buckets are 5 min and flushed after they close; older than this means ingestion stalled
const STALE_AFTER_MS = 20 * 60_000

const collector = ref<CollectorHealth | null>(null)
const gaps = ref<GapSummary | null>(null)
const failed = ref(false)
const checkedAt = ref<Date | null>(null)
let timer: number | null = null

async function poll() {
  try {
    const [c, g] = await Promise.all([
      axios.get<CollectorHealth>('/health/collector', { timeout: 8000 }),
      axios.get<GapSummary>('/health/gaps', { timeout: 8000 }).catch(() => null),
    ])
    collector.value = c.data
    gaps.value = g?.data ?? null
    failed.value = false
  } catch {
    failed.value = true
  }
  checkedAt.value = new Date()
}

const hm = (iso: string) => parseApiTime(iso).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })

const state = computed<{ level: 'ok' | 'warn' | 'bad' | 'unknown'; label: string; detail: string }>(() => {
  if (!checkedAt.value) return { level: 'unknown', label: 'Coletor…', detail: 'Verificando o coletor' }
  if (failed.value) return { level: 'bad', label: 'Sem status', detail: 'Não foi possível consultar a saúde do coletor no backend.' }
  const c = collector.value
  if (!c?.reachable || !c.health) return { level: 'bad', label: 'Coletor parado', detail: 'O coletor não respondeu. Os gráficos não estão recebendo dados novos.' }
  const last = c.health.last_bucket_persisted
  const parts = [`Último bucket gravado: ${last ? hm(last) : '—'}`]
  if (c.health.active_links != null) parts.push(`Links ativos: ${c.health.active_links}`)
  if (last && Date.now() - parseApiTime(last).getTime() > STALE_AFTER_MS) {
    return { level: 'warn', label: 'Dados atrasados', detail: `Nenhum dado novo gravado desde ${hm(last)}.\n${parts.join('\n')}` }
  }
  const nGaps = gaps.value?.links_with_gaps ?? 0
  if (nGaps > 0) {
    return { level: 'warn', label: `Lacunas em ${nGaps} link${nGaps > 1 ? 's' : ''}`, detail: `Na última hora, ${nGaps} link(s) ficaram sem dados em algum intervalo de 5 min.\n${parts.join('\n')}` }
  }
  return { level: 'ok', label: 'Coleta OK', detail: parts.join('\n') }
})

onMounted(() => {
  poll()
  timer = window.setInterval(poll, POLL_MS)
})
onBeforeUnmount(() => { if (timer !== null) window.clearInterval(timer) })
</script>

<template>
  <span class="collector-status" :class="`is-${state.level}`" :title="state.detail" role="status">
    <span class="collector-status__dot" aria-hidden="true" />
    {{ state.label }}
  </span>
</template>

<style scoped>
.collector-status {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 3px 10px;
  font-size: 12px; color: var(--text-muted);
  border: 1px solid var(--border); border-radius: 12px;
  background: var(--surface);
  cursor: default; white-space: nowrap;
}
.collector-status__dot { width: 8px; height: 8px; border-radius: 50%; background: #9aa8ae; }
.is-ok .collector-status__dot { background: #2e9d6b; }
.is-warn { color: #8a5a10; border-color: rgba(200, 140, 30, 0.45); background: rgba(240, 180, 60, 0.1); }
.is-warn .collector-status__dot { background: #d9961c; }
.is-bad { color: #8f3524; border-color: rgba(188, 72, 50, 0.45); background: rgba(188, 72, 50, 0.08); }
.is-bad .collector-status__dot { background: var(--danger); }
</style>
