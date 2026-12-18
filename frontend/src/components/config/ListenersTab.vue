<script setup lang="ts">
import { ref, onMounted } from 'vue'
import http, { type CollectorListener } from '../../api'
import { confirmDialog, alertDialog } from '../../composables/useDialog'
import { apiDetail } from '../../composables/errors'

const listeners = ref<CollectorListener[]>([])
const loading = ref(false)
const error = ref('')
const showModal = ref(false)
const isNewVersion = ref(false)
const saving = ref(false)
const saveError = ref('')
const editListenerId = ref<number | null>(null)

const form = ref({
  name: '',
  protocol: 'netflow_v9',
  bind_host: '0.0.0.0',
  port: '',
  enabled: true,
  change_reason: '',
})

function resetForm() {
  form.value = { name: '', protocol: 'netflow_v9', bind_host: '0.0.0.0', port: '', enabled: true, change_reason: '' }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const { data } = await http.get<CollectorListener[]>('/collector/listeners')
    // only active (valid_to null) per listener_id — keep latest
    const seen = new Set<number>()
    listeners.value = data.filter(l => {
      if (seen.has(l.collector_listener_id)) return false
      seen.add(l.collector_listener_id)
      return true
    })
  } catch {
    error.value = 'Erro ao carregar listeners'
  } finally {
    loading.value = false
  }
}

function openCreate() {
  resetForm()
  isNewVersion.value = false
  editListenerId.value = null
  saveError.value = ''
  showModal.value = true
}

function openVersion(l: CollectorListener) {
  form.value = {
    name: l.name,
    protocol: l.protocol,
    bind_host: l.bind_host,
    port: String(l.port),
    enabled: l.enabled,
    change_reason: '',
  }
  isNewVersion.value = true
  editListenerId.value = l.collector_listener_id
  saveError.value = ''
  showModal.value = true
}

async function save() {
  saving.value = true
  saveError.value = ''
  try {
    const payload = {
      name: form.value.name,
      protocol: form.value.protocol,
      bind_host: form.value.bind_host,
      port: Number(form.value.port),
      enabled: form.value.enabled,
      change_reason: form.value.change_reason || null,
    }
    if (isNewVersion.value && editListenerId.value !== null) {
      await http.post(`/collector/listeners/${editListenerId.value}/versions`, payload)
    } else {
      await http.post('/collector/listeners', payload)
    }
    showModal.value = false
    await load()
  } catch (e: any) {
    saveError.value = e?.response?.data?.detail ?? 'Erro ao salvar'
  } finally {
    saving.value = false
  }
}

async function disable(l: CollectorListener) {
  const ok = await confirmDialog({
    title: 'Desativar listener',
    message: `Desativar o listener "${l.name}"? O coletor deixa de escutar a porta ${l.port}/${l.protocol} e os fluxos enviados a ela serão perdidos.`,
    confirmText: 'Desativar',
    danger: true,
  })
  if (!ok) return
  try {
    await http.delete(`/collector/listeners/${l.collector_listener_id}`)
    await load()
  } catch (e) {
    await alertDialog({ title: 'Não foi possível desativar', message: apiDetail(e, 'Erro ao desativar o listener.') })
  }
}

onMounted(load)
</script>

<template>
  <div>
    <div v-if="loading" style="color:var(--text-muted)">Carregando…</div>
    <div v-else-if="error" class="error-msg">{{ error }}</div>
    <div v-else>
      <div class="table-toolbar">
        <button class="btn-primary" @click="openCreate">+ Novo listener</button>
      </div>
      <table class="data-table">
        <thead>
          <tr>
            <th>Nome</th>
            <th>Protocolo</th>
            <th>Host</th>
            <th>Porta</th>
            <th>Status</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="listeners.length === 0">
            <td colspan="6" style="text-align:center;color:var(--text-muted)">Nenhum listener cadastrado</td>
          </tr>
          <tr v-for="l in listeners" :key="l.id" :class="{ 'row-disabled': !l.enabled || l.valid_to }">
            <td>{{ l.name }}</td>
            <td><span class="badge badge-blue">{{ l.protocol }}</span></td>
            <td>{{ l.bind_host }}</td>
            <td>{{ l.port }}</td>
            <td>
              <span v-if="l.valid_to" class="badge badge-gray">desativado</span>
              <span v-else-if="l.enabled" class="badge badge-green">ativo</span>
              <span v-else class="badge badge-gray">inativo</span>
            </td>
            <td class="row-actions">
              <button v-if="!l.valid_to" class="btn-secondary btn-sm" @click="openVersion(l)">Nova versão</button>
              <button v-if="!l.valid_to" class="btn-danger btn-sm" @click="disable(l)">Desativar</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="showModal" class="modal-overlay" @click.self="showModal = false">
      <div class="modal">
        <p class="modal-title">{{ isNewVersion ? 'Nova versão do listener' : 'Novo listener' }}</p>
        <div class="form-grid">
          <div class="form-group" :style="isNewVersion ? 'grid-column:span 2' : ''">
            <label>Nome</label>
            <input v-model="form.name" :disabled="isNewVersion" placeholder="nf-core-01" />
          </div>
          <div class="form-group">
            <label>Protocolo</label>
            <select v-model="form.protocol">
              <option value="netflow_v9">NetFlow v9</option>
              <option value="ipfix">IPFIX</option>
            </select>
          </div>
          <div class="form-group">
            <label>Porta UDP</label>
            <input v-model="form.port" type="number" min="1024" max="65535" placeholder="9995" />
          </div>
          <div class="form-group">
            <label>Bind host</label>
            <input v-model="form.bind_host" placeholder="0.0.0.0" />
          </div>
          <div class="form-group">
            <label>Ativo</label>
            <select v-model="form.enabled">
              <option :value="true">Sim</option>
              <option :value="false">Não</option>
            </select>
          </div>
          <div class="form-group" style="grid-column:span 2">
            <label>Motivo da alteração</label>
            <input v-model="form.change_reason" placeholder="opcional" />
          </div>
        </div>
        <p v-if="saveError" class="error-msg">{{ saveError }}</p>
        <div class="modal-actions">
          <button class="btn-secondary" @click="showModal = false">Cancelar</button>
          <button class="btn-primary" :disabled="saving" @click="save">{{ saving ? 'Salvando…' : 'Salvar' }}</button>
        </div>
      </div>
    </div>
  </div>
</template>
