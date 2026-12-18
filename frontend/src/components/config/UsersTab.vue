<script setup lang="ts">
import { ref, onMounted } from 'vue'
import http, { type User } from '../../api'
import { confirmDialog, alertDialog } from '../../composables/useDialog'
import { apiDetail } from '../../composables/errors'

const users = ref<User[]>([])
const loading = ref(false)
const error = ref('')
const showModal = ref(false)
const showResetModal = ref(false)
const isEdit = ref(false)
const saving = ref(false)
const saveError = ref('')
const editId = ref<number | null>(null)
const resetUserId = ref<number | null>(null)
const newPassword = ref('')
const resetError = ref('')
const resetting = ref(false)

const form = ref({ name: '', username: '', email: '', password: '', role: 'leitura', is_active: true })

function resetForm() {
  form.value = { name: '', username: '', email: '', password: '', role: 'leitura', is_active: true }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const { data } = await http.get<User[]>('/users')
    users.value = data
  } catch {
    error.value = 'Erro ao carregar usuários'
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

function openEdit(u: User) {
  isEdit.value = true
  editId.value = u.id
  form.value = { name: u.name, username: u.username, email: u.email, password: '', role: u.role, is_active: u.is_active }
  saveError.value = ''
  showModal.value = true
}

async function save() {
  saving.value = true
  saveError.value = ''
  try {
    if (isEdit.value && editId.value !== null) {
      const payload: Record<string, unknown> = { name: form.value.name, username: form.value.username, email: form.value.email, role: form.value.role, is_active: form.value.is_active }
      await http.patch(`/users/${editId.value}`, payload)
    } else {
      await http.post('/users', form.value)
    }
    showModal.value = false
    await load()
  } catch (e: any) {
    saveError.value = e?.response?.data?.detail ?? 'Erro ao salvar'
  } finally {
    saving.value = false
  }
}

async function del(u: User) {
  const ok = await confirmDialog({
    title: 'Excluir usuário',
    message: `Excluir o usuário "${u.username}"? Ele perde o acesso imediatamente.`,
    confirmText: 'Excluir',
    danger: true,
  })
  if (!ok) return
  try {
    await http.delete(`/users/${u.id}`)
    await load()
  } catch (e) {
    await alertDialog({ title: 'Não foi possível excluir', message: apiDetail(e, 'Erro ao excluir o usuário.') })
  }
}

function openReset(u: User) {
  resetUserId.value = u.id
  newPassword.value = ''
  resetError.value = ''
  showResetModal.value = true
}

async function doReset() {
  if (!newPassword.value) { resetError.value = 'Informe a nova senha'; return }
  resetting.value = true
  resetError.value = ''
  try {
    await http.post(`/users/${resetUserId.value}/reset-password`, { password: newPassword.value })
    showResetModal.value = false
  } catch (e: any) {
    resetError.value = e?.response?.data?.detail ?? 'Erro ao redefinir'
  } finally {
    resetting.value = false
  }
}

onMounted(load)
</script>

<template>
  <div>
    <div class="page-header">
      <span style="color:var(--text-muted);font-size:13px">Usuários locais do sistema</span>
      <button class="btn-primary btn-sm" @click="openCreate">+ Adicionar usuário</button>
    </div>

    <div v-if="loading" style="color:var(--text-muted)">Carregando…</div>
    <div v-else-if="error" class="error-msg">{{ error }}</div>
    <div v-else class="card" style="padding:0;overflow:hidden">
      <table>
        <thead>
          <tr>
            <th>Nome</th>
            <th>Usuário</th>
            <th>Email</th>
            <th>Role</th>
            <th>Status</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="u in users" :key="u.id">
            <td>{{ u.name }}</td>
            <td><code>{{ u.username }}</code></td>
            <td>{{ u.email }}</td>
            <td>
              <span class="badge" :class="u.role === 'admin' ? 'badge-blue' : 'badge-gray'">{{ u.role }}</span>
            </td>
            <td>
              <span class="badge" :class="u.is_active ? 'badge-green' : 'badge-red'">{{ u.is_active ? 'Ativo' : 'Inativo' }}</span>
            </td>
            <td style="display:flex;gap:6px">
              <button class="btn-secondary btn-sm" @click="openEdit(u)">Editar</button>
              <button class="btn-secondary btn-sm" @click="openReset(u)">Senha</button>
              <button class="btn-danger btn-sm" @click="del(u)">Excluir</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="showModal" class="modal-overlay" @click.self="showModal = false">
      <div class="modal">
        <p class="modal-title">{{ isEdit ? 'Editar usuário' : 'Novo usuário' }}</p>
        <div class="form-group">
          <label>Nome *</label>
          <input v-model="form.name" placeholder="Nome completo" />
        </div>
        <div class="form-group">
          <label>Usuário *</label>
          <input v-model="form.username" placeholder="ex: joao.silva" :disabled="isEdit" />
        </div>
        <div class="form-group">
          <label>Email *</label>
          <input v-model="form.email" type="email" placeholder="user@example.com" />
        </div>
        <div v-if="!isEdit" class="form-group">
          <label>Senha *</label>
          <input v-model="form.password" type="password" placeholder="••••••••" />
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:0 14px">
          <div class="form-group">
            <label>Role</label>
            <select v-model="form.role">
              <option value="admin">admin</option>
              <option value="leitura">leitura</option>
            </select>
          </div>
          <div class="form-group">
            <label>Status</label>
            <select v-model="form.is_active">
              <option :value="true">Ativo</option>
              <option :value="false">Inativo</option>
            </select>
          </div>
        </div>
        <p v-if="saveError" class="error-msg">{{ saveError }}</p>
        <div class="modal-actions">
          <button class="btn-secondary" @click="showModal = false">Cancelar</button>
          <button class="btn-primary" :disabled="saving" @click="save">{{ saving ? 'Salvando…' : 'Salvar' }}</button>
        </div>
      </div>
    </div>

    <div v-if="showResetModal" class="modal-overlay" @click.self="showResetModal = false">
      <div class="modal">
        <p class="modal-title">Redefinir senha</p>
        <div class="form-group">
          <label>Nova senha *</label>
          <input v-model="newPassword" type="password" placeholder="••••••••" autofocus />
        </div>
        <p v-if="resetError" class="error-msg">{{ resetError }}</p>
        <div class="modal-actions">
          <button class="btn-secondary" @click="showResetModal = false">Cancelar</button>
          <button class="btn-primary" :disabled="resetting" @click="doReset">{{ resetting ? 'Salvando…' : 'Redefinir' }}</button>
        </div>
      </div>
    </div>
  </div>
</template>
