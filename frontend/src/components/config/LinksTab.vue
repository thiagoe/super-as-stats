<script setup lang="ts">
import { ref, onMounted } from 'vue'
import http, { type MonitoredLink } from '../../api'
import { confirmDialog, alertDialog } from '../../composables/useDialog'
import { apiDetail } from '../../composables/errors'

const links = ref<MonitoredLink[]>([])
const loading = ref(false)
const error = ref('')
const showModal = ref(false)
const isEdit = ref(false)
const saving = ref(false)
const saveError = ref('')
const editId = ref<number | null>(null)

// ── import/export ─────────────────────────────────────────────────────────────
const showImport = ref(false)
const importText = ref('')
const importRouterNames = ref('')  // "ip=name" lines, one per line
const importError = ref('')
const importResult = ref<{ lines_read: number; links_imported: number; routers_created: number; routers_reused: number } | null>(null)
const importing = ref(false)

function openImport() {
  importText.value = ''
  importRouterNames.value = ''
  importError.value = ''
  importResult.value = null
  showImport.value = true
}

async function doImport() {
  importing.value = true
  importError.value = ''
  importResult.value = null
  const router_names: Record<string, string> = {}
  for (const line of importRouterNames.value.split('\n')) {
    const trimmed = line.trim()
    if (!trimmed) continue
    const idx = trimmed.indexOf('=')
    if (idx < 1) continue
    router_names[trimmed.slice(0, idx).trim()] = trimmed.slice(idx + 1).trim()
  }
  try {
    const { data } = await http.post('/links/import', {
      text: importText.value,
      router_names: Object.keys(router_names).length ? router_names : undefined,
    })
    importResult.value = data
    await load()
  } catch (e: any) {
    const detail = e?.response?.data?.detail
    if (detail?.errors) {
      importError.value = detail.errors.map((err: any) => `Linha ${err.line}: ${err.reason}`).join('\n')
    } else if (typeof detail === 'string') {
      importError.value = detail
    } else {
      importError.value = 'Erro ao importar'
    }
  } finally {
    importing.value = false
  }
}

async function doExport() {
  const { data } = await http.get('/links/export', { responseType: 'blob' })
  const url = URL.createObjectURL(new Blob([data as BlobPart], { type: 'text/plain' }))
  const a = document.createElement('a')
  a.href = url
  a.download = 'knownlinks'
  a.click()
  URL.revokeObjectURL(url)
}

const form = ref({
  router_ip: '',
  router_name: '',
  ifindex: '',
  vlan: '',
  tag: '',
  description: '',
  color_hex: '#4f7dff',
  sampling_rate_in: '1',
  sampling_rate_out: '1',
  peer_asn: '',
  protocol: 'netflow_v9',
  enabled: true,
  change_reason: '',
})

function resetForm() {
  form.value = {
    router_ip: '', router_name: '', ifindex: '', vlan: '',
    tag: '', description: '', color_hex: '#4f7dff',
    sampling_rate_in: '1', sampling_rate_out: '1', peer_asn: '',
    protocol: 'netflow_v9', enabled: true, change_reason: '',
  }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const { data } = await http.get<MonitoredLink[]>('/links')
    links.value = data
  } catch {
    error.value = 'Erro ao carregar links'
  } finally {
    loading.value = false
  }
}

function openCreate() {
  isEdit.value = false
  editId.value = null
  resetForm()
  saveError.value = ''
  showModal.value = true
}

function openEdit(link: MonitoredLink) {
  isEdit.value = true
  editId.value = link.id
  form.value = {
    router_ip: link.router_ip_snapshot,
    router_name: link.router_name_snapshot,
    ifindex: String(link.ifindex),
    vlan: link.vlan != null ? String(link.vlan) : '',
    tag: link.tag,
    description: link.description,
    color_hex: link.color_hex,
    sampling_rate_in: String(link.sampling_rate_in),
    sampling_rate_out: String(link.sampling_rate_out),
    peer_asn: link.peer_asn != null ? String(link.peer_asn) : '',
    protocol: link.protocol,
    enabled: link.enabled,
    change_reason: '',
  }
  saveError.value = ''
  showModal.value = true
}

async function save() {
  saving.value = true
  saveError.value = ''
  const payload = {
    router_ip: form.value.router_ip.trim(),
    router_name: form.value.router_name.trim(),
    ifindex: parseInt(form.value.ifindex),
    vlan: form.value.vlan !== '' ? parseInt(form.value.vlan) : null,
    tag: form.value.tag.trim(),
    description: form.value.description.trim(),
    color_hex: form.value.color_hex,
    sampling_rate_in: parseInt(form.value.sampling_rate_in),
    sampling_rate_out: parseInt(form.value.sampling_rate_out),
    peer_asn: String(form.value.peer_asn).trim() !== '' ? parseInt(String(form.value.peer_asn)) : null,
    protocol: form.value.protocol,
    enabled: form.value.enabled,
    change_reason: form.value.change_reason || null,
  }
  try {
    if (isEdit.value && editId.value !== null) {
      await http.post(`/links/${editId.value}/versions`, payload)
    } else {
      await http.post('/links', payload)
    }
    showModal.value = false
    await load()
  } catch (e: any) {
    saveError.value = e?.response?.data?.detail ?? 'Erro ao salvar'
  } finally {
    saving.value = false
  }
}

async function disable(link: MonitoredLink) {
  const ok = await confirmDialog({
    title: 'Desativar link',
    message: `Desativar o link "${link.tag}"? A versão atual é encerrada e o coletor para de contabilizar este link. O histórico de tráfego é mantido.`,
    confirmText: 'Desativar',
    danger: true,
  })
  if (!ok) return
  try {
    await http.delete(`/links/${link.id}`)
    await load()
  } catch (e) {
    await alertDialog({ title: 'Não foi possível desativar', message: apiDetail(e, 'Erro ao desativar o link.') })
  }
}

// ── permanent delete ──────────────────────────────────────────────────────────
interface DeletePreview {
  link_ids: number[]
  tags: string[]
  has_active_version: boolean
  traffic_rows: number
  peer_rows: number
  orphan_routers: { id: number; router_ip: string; router_name: string }[]
}

const delTarget = ref<MonitoredLink | null>(null)
const delPreview = ref<DeletePreview | null>(null)
const delLoading = ref(false)
const delRunning = ref(false)
const delError = ref('')
const delTraffic = ref(false)
const delConfirmTag = ref('')

const hasTraffic = () => !!delPreview.value && (delPreview.value.traffic_rows > 0 || delPreview.value.peer_rows > 0)
const canDelete = () =>
  !!delPreview.value && !delRunning.value &&
  delConfirmTag.value.trim() === delTarget.value?.tag &&
  (!hasTraffic() || delTraffic.value)

async function openDelete(link: MonitoredLink) {
  delTarget.value = link
  delPreview.value = null
  delError.value = ''
  delTraffic.value = false
  delConfirmTag.value = ''
  delLoading.value = true
  try {
    const { data } = await http.get<DeletePreview>(`/links/${link.id}/delete-preview`)
    delPreview.value = data
  } catch (e: any) {
    delError.value = e?.response?.data?.detail ?? 'Erro ao carregar prévia da exclusão'
  } finally {
    delLoading.value = false
  }
}

async function doDelete() {
  if (!delTarget.value || !canDelete()) return
  delRunning.value = true
  delError.value = ''
  try {
    const { data } = await http.delete(`/links/${delTarget.value.id}/purge`, {
      params: { delete_traffic: delTraffic.value },
    })
    if (data?.traffic_delete_error) {
      await alertDialog({ title: 'Link excluído com aviso', message: `O link foi excluído, mas falhou ao apagar o tráfego: ${data.traffic_delete_error}` })
    }
    delTarget.value = null
    await load()
  } catch (e: any) {
    delError.value = e?.response?.data?.detail ?? 'Erro ao excluir'
  } finally {
    delRunning.value = false
  }
}

const fmtInt = (n: number) => n.toLocaleString('pt-BR')

onMounted(load)
</script>

<template>
  <div>
    <div class="page-header">
      <span style="color:var(--text-muted);font-size:13px">Links monitorados ativos e históricos</span>
      <div style="display:flex;gap:6px">
        <button class="btn-secondary btn-sm" @click="doExport">Exportar knownlinks</button>
        <button class="btn-secondary btn-sm" @click="openImport">Importar knownlinks</button>
        <button class="btn-primary btn-sm" @click="openCreate">+ Adicionar link</button>
      </div>
    </div>

    <div v-if="loading" style="color:var(--text-muted)">Carregando…</div>
    <div v-else-if="error" class="error-msg">{{ error }}</div>
    <div v-else class="card" style="padding:0;overflow:hidden">
      <table>
        <thead>
          <tr>
            <th>Tag</th>
            <th>Descrição</th>
            <th>Roteador</th>
            <th>ifindex</th>
            <th>VLAN</th>
            <th>Protocolo</th>
            <th>Sampling</th>
            <th>Status</th>
            <th>Cor</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="lnk in links" :key="lnk.id">
            <td><code>{{ lnk.tag }}</code></td>
            <td>{{ lnk.description }}</td>
            <td>
              <div>{{ lnk.router_name_snapshot }}</div>
              <div style="color:var(--text-muted);font-size:11px">{{ lnk.router_ip_snapshot }}</div>
            </td>
            <td>{{ lnk.ifindex }}</td>
            <td>{{ lnk.vlan ?? '—' }}</td>
            <td>{{ lnk.protocol }}</td>
            <td>{{ lnk.sampling_rate_in === lnk.sampling_rate_out ? lnk.sampling_rate_in : `${lnk.sampling_rate_in}/${lnk.sampling_rate_out}` }}</td>
            <td>
              <span v-if="lnk.valid_to" class="badge badge-gray">Encerrado</span>
              <span v-else-if="lnk.enabled" class="badge badge-green">Ativo</span>
              <span v-else class="badge badge-red">Desativado</span>
            </td>
            <td>
              <span class="color-swatch" :style="{ background: lnk.color_hex }" :title="lnk.color_hex" />
            </td>
            <td class="row-actions">
              <button v-if="!lnk.valid_to" class="btn-secondary btn-sm" @click="openEdit(lnk)">Editar</button>
              <button v-if="!lnk.valid_to" class="btn-danger btn-sm" @click="disable(lnk)">Desativar</button>
              <button class="btn-danger btn-sm" title="Excluir definitivamente (todas as versões)" @click="openDelete(lnk)">Excluir</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- import modal -->
    <div v-if="showImport" class="modal-overlay" @click.self="showImport = false">
      <div class="modal" style="width:620px">
        <p class="modal-title">Importar knownlinks</p>
        <div class="form-group">
          <label>Conteúdo do arquivo (formato legado, campos separados por TAB)</label>
          <textarea
            v-model="importText"
            rows="8"
            style="width:100%;resize:vertical;font-family:monospace;font-size:12px"
            placeholder="10.0.0.1&#9;101&#9;LINK-01&#9;Descrição&#9;2C7A7B&#9;1024"
          />
        </div>
        <div class="form-group">
          <label>Mapeamento router_ip → router_name (opcional, uma por linha: ip=nome)</label>
          <textarea
            v-model="importRouterNames"
            rows="3"
            style="width:100%;resize:vertical;font-family:monospace;font-size:12px"
            placeholder="10.0.0.1=sp-core-01"
          />
        </div>
        <div v-if="importResult" class="import-result">
          ✓ {{ importResult.links_imported }} links importados · {{ importResult.routers_created }} roteadores criados · {{ importResult.routers_reused }} reutilizados
        </div>
        <pre v-if="importError" class="import-error">{{ importError }}</pre>
        <div class="modal-actions">
          <button class="btn-secondary" @click="showImport = false">Fechar</button>
          <button class="btn-primary" :disabled="importing || !importText.trim()" @click="doImport">
            {{ importing ? 'Importando…' : 'Importar' }}
          </button>
        </div>
      </div>
    </div>

    <!-- permanent delete modal -->
    <div v-if="delTarget" class="modal-overlay" @click.self="delTarget = null">
      <div class="modal" style="width:520px">
        <p class="modal-title">Excluir link definitivamente</p>
        <div v-if="delLoading" style="color:var(--text-muted)">Verificando dependências…</div>
        <template v-else-if="delPreview">
          <p class="del-warn">
            Esta ação remove o link <code>{{ delTarget.tag }}</code> e <b>todas as suas versões</b>
            ({{ delPreview.link_ids.length }}: #{{ delPreview.link_ids.join(', #') }}). Não pode ser desfeita;
            o conteúdo fica registrado na auditoria.
          </p>
          <ul class="del-list">
            <li v-if="delPreview.has_active_version">A versão ativa será encerrada e o coletor deixará de gravar este link.</li>
            <li v-if="delPreview.tags.length > 1">Tags nas versões: {{ delPreview.tags.join(', ') }}</li>
            <li v-for="r in delPreview.orphan_routers" :key="r.id">
              O roteador <b>{{ r.router_name }}</b> ({{ r.router_ip }}) ficará sem links e também será removido.
            </li>
            <li v-if="!hasTraffic()">Nenhum dado de tráfego associado.</li>
          </ul>
          <label v-if="hasTraffic()" class="del-traffic">
            <input type="checkbox" v-model="delTraffic" />
            Apagar também os dados de tráfego ({{ fmtInt(delPreview.traffic_rows) }} linhas em traffic_5m,
            {{ fmtInt(delPreview.peer_rows) }} em traffic_peer_5m). Obrigatório para excluir.
          </label>
          <div class="form-group">
            <label>Digite a tag <code>{{ delTarget.tag }}</code> para confirmar</label>
            <input v-model="delConfirmTag" :placeholder="delTarget.tag" @keyup.enter="doDelete" />
          </div>
        </template>
        <p v-if="delError" class="error-msg">{{ delError }}</p>
        <div class="modal-actions">
          <button class="btn-secondary" @click="delTarget = null">Cancelar</button>
          <button class="btn-danger" :disabled="!canDelete()" @click="doDelete">
            {{ delRunning ? 'Excluindo…' : 'Excluir definitivamente' }}
          </button>
        </div>
      </div>
    </div>

    <div v-if="showModal" class="modal-overlay" @click.self="showModal = false">
      <div class="modal">
        <p class="modal-title">{{ isEdit ? 'Editar link (nova versão)' : 'Adicionar link' }}</p>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:0 14px">
          <div class="form-group">
            <label>Router IP *</label>
            <input v-model="form.router_ip" placeholder="10.0.0.1" />
          </div>
          <div class="form-group">
            <label>Router Name *</label>
            <input v-model="form.router_name" placeholder="sp-core-01" />
          </div>
          <div class="form-group">
            <label>ifindex *</label>
            <input v-model="form.ifindex" type="number" min="1" />
          </div>
          <div class="form-group">
            <label>VLAN</label>
            <input v-model="form.vlan" type="number" placeholder="opcional" />
          </div>
          <div class="form-group">
            <label>Tag * (máx 12 chars)</label>
            <input v-model="form.tag" maxlength="12" placeholder="LINK-01" />
          </div>
          <div class="form-group">
            <label>Protocolo</label>
            <select v-model="form.protocol">
              <option value="netflow_v9">NetFlow v9</option>
              <option value="ipfix">IPFIX</option>
            </select>
          </div>
          <div class="form-group" style="grid-column:span 2">
            <label>Descrição *</label>
            <input v-model="form.description" placeholder="IX-PTT-SP-V4" />
          </div>
          <div class="form-group">
            <label>Sampling in</label>
            <input v-model="form.sampling_rate_in" type="number" min="1" />
          </div>
          <div class="form-group">
            <label>Sampling out</label>
            <input v-model="form.sampling_rate_out" type="number" min="1" />
          </div>
          <div class="form-group" style="grid-column:span 2">
            <label>Peer AS fixo (links de trânsito com um único vizinho)</label>
            <input v-model="form.peer_asn" type="number" min="1" placeholder="opcional — em IX o peer vem do next-hop (PeeringDB)" />
          </div>
          <div class="form-group">
            <label>Cor</label>
            <div style="display:flex;gap:8px;align-items:center">
              <input type="color" v-model="form.color_hex" style="width:36px;height:32px;padding:2px" />
              <input v-model="form.color_hex" style="flex:1" placeholder="#4f7dff" />
            </div>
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
          <button class="btn-primary" :disabled="saving" @click="save">
            {{ saving ? 'Salvando…' : 'Salvar' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.color-swatch {
  display: inline-block;
  width: 16px; height: 16px;
  border-radius: 3px;
  border: 1px solid var(--border);
  vertical-align: middle;
}
.import-result {
  background: rgba(15,138,127,0.1);
  border: 1px solid rgba(15,138,127,0.3);
  border-radius: var(--radius);
  padding: 8px 12px;
  font-size: 12px;
  color: #0a6159;
  margin-bottom: 10px;
}
.del-warn { font-size: 13px; margin: 0 0 8px; }
.del-list { font-size: 12px; color: var(--text-muted); margin: 0 0 12px; padding-left: 18px; }
.del-list li { margin-bottom: 3px; }
.del-traffic {
  display: flex; gap: 8px; align-items: flex-start;
  font-size: 12px; color: var(--danger);
  background: rgba(188,72,50,0.08);
  border: 1px solid rgba(188,72,50,0.25);
  border-radius: var(--radius);
  padding: 8px 10px; margin-bottom: 12px;
}
.import-error {
  background: rgba(188,72,50,0.08);
  border: 1px solid rgba(188,72,50,0.25);
  border-radius: var(--radius);
  padding: 8px 12px;
  font-size: 12px;
  color: var(--danger);
  margin-bottom: 10px;
  white-space: pre-wrap;
}
</style>
