<script setup lang="ts">
import { ref, onMounted } from 'vue'
import http from '../../api'
import { parseApiTime } from '../../composables/chartUtils'

interface AuditEntry {
  id: number
  user_id: number | null
  entity_type: string
  entity_id: number | null
  action: string
  created_at: string
}

const entries = ref<AuditEntry[]>([])
const loading = ref(false)
const error = ref('')
const page = ref(1)
const hasMore = ref(true)
const PAGE_SIZE = 50

function fmt(iso: string) {
  return parseApiTime(iso).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })
}

function actionBadge(action: string) {
  if (['create', 'import'].includes(action)) return 'badge-green'
  if (['disable', 'delete'].includes(action)) return 'badge-red'
  if (action === 'version') return 'badge-blue'
  return 'badge-gray'
}

async function load(reset = false) {
  if (reset) { page.value = 1; entries.value = [] }
  loading.value = true
  error.value = ''
  try {
    const { data } = await http.get<AuditEntry[]>('/audit', { params: { page: page.value, page_size: PAGE_SIZE } })
    entries.value = reset ? data : [...entries.value, ...data]
    hasMore.value = data.length === PAGE_SIZE
  } catch {
    error.value = 'Erro ao carregar auditoria'
  } finally {
    loading.value = false
  }
}

async function loadMore() {
  page.value++
  await load()
}

onMounted(() => load(true))
</script>

<template>
  <div>
    <div v-if="error" class="error-msg">{{ error }}</div>
    <table class="data-table">
      <thead>
        <tr>
          <th>Data</th>
          <th>Ação</th>
          <th>Entidade</th>
          <th>ID</th>
          <th>Usuário</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="entries.length === 0 && !loading">
          <td colspan="5" style="text-align:center;color:var(--text-muted)">Sem registros</td>
        </tr>
        <tr v-for="e in entries" :key="e.id">
          <td style="white-space:nowrap;font-size:12px">{{ fmt(e.created_at) }}</td>
          <td><span class="badge" :class="actionBadge(e.action)">{{ e.action }}</span></td>
          <td style="font-size:12px">{{ e.entity_type }}</td>
          <td style="font-size:12px;color:var(--text-muted)">{{ e.entity_id ?? '—' }}</td>
          <td style="font-size:12px;color:var(--text-muted)">{{ e.user_id ?? '—' }}</td>
        </tr>
      </tbody>
    </table>
    <div v-if="loading" style="text-align:center;color:var(--text-muted);padding:16px">Carregando…</div>
    <div v-if="hasMore && !loading" style="text-align:center;padding:12px">
      <button class="btn-secondary btn-sm" @click="loadMore">Carregar mais</button>
    </div>
  </div>
</template>
