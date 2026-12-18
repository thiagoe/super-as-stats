<script setup lang="ts">
import { ref, onMounted } from 'vue'
import http from '../../api'
import { confirmDialog, alertDialog } from '../../composables/useDialog'
import { apiDetail } from '../../composables/errors'

interface RouterUsage {
  id: number
  router_ip: string
  router_name: string
  enabled: boolean
  link_versions: number
  active_links: number
}

const routers = ref<RouterUsage[]>([])
const loading = ref(false)
const error = ref('')

async function load() {
  loading.value = true
  error.value = ''
  try {
    const { data } = await http.get<RouterUsage[]>('/routers/usage/all')
    routers.value = data
  } catch {
    error.value = 'Erro ao carregar roteadores'
  } finally {
    loading.value = false
  }
}

async function remove(r: RouterUsage) {
  const ok = await confirmDialog({
    title: 'Excluir roteador',
    message: `Excluir o roteador "${r.router_name}" (${r.router_ip})? Esta ação não pode ser desfeita.`,
    confirmText: 'Excluir',
    danger: true,
  })
  if (!ok) return
  try {
    await http.delete(`/routers/${r.id}`)
    await load()
  } catch (e) {
    await alertDialog({ title: 'Não foi possível excluir', message: apiDetail(e, 'Erro ao excluir o roteador.') })
  }
}

onMounted(load)
</script>

<template>
  <div>
    <div class="page-header">
      <span style="color:var(--text-muted);font-size:13px">
        Roteadores cadastrados. Só é possível excluir os que não têm nenhuma versão de link — exclua os links antes.
      </span>
    </div>
    <div v-if="loading" style="color:var(--text-muted)">Carregando…</div>
    <div v-else-if="error" class="error-msg">{{ error }}</div>
    <div v-else class="card" style="padding:0;overflow:hidden">
      <table>
        <thead>
          <tr><th>Nome</th><th>IP</th><th>Links ativos</th><th>Versões de link</th><th></th></tr>
        </thead>
        <tbody>
          <tr v-for="r in routers" :key="r.id">
            <td>{{ r.router_name }}</td>
            <td><code>{{ r.router_ip }}</code></td>
            <td>{{ r.active_links }}</td>
            <td>
              {{ r.link_versions }}
              <span v-if="r.link_versions === 0" class="badge badge-gray" style="margin-left:6px">sem uso</span>
            </td>
            <td class="row-actions">
              <button
                class="btn-danger btn-sm"
                :disabled="r.link_versions > 0"
                :title="r.link_versions > 0 ? 'Há links usando este roteador' : 'Excluir roteador'"
                @click="remove(r)"
              >Excluir</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
