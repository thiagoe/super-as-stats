<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()
const username = ref('')
const password = ref('')
const error = ref('')
const loading = ref(false)

async function submit() {
  error.value = ''
  loading.value = true
  try {
    await auth.login(username.value, password.value)
    router.push('/')
  } catch {
    error.value = 'Usuário ou senha inválidos'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <div class="login-card card">
      <div class="login-header">
        <span class="login-logo">SAS</span>
        <h1 class="login-title">Super-AS-Stats</h1>
        <p class="login-sub">Monitoramento de tráfego por ASN</p>
      </div>
      <form @submit.prevent="submit">
        <div class="form-group">
          <label>Usuário</label>
          <input v-model="username" type="text" placeholder="username" autocomplete="username" autofocus />
        </div>
        <div class="form-group">
          <label>Senha</label>
          <input v-model="password" type="password" placeholder="••••••••" autocomplete="current-password" />
        </div>
        <p v-if="error" class="error-msg">{{ error }}</p>
        <button type="submit" class="btn-primary" :disabled="loading" style="width:100%;margin-top:8px">
          {{ loading ? 'Entrando…' : 'Entrar' }}
        </button>
      </form>
    </div>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--bg);
}
.login-card { width: 340px; }
.login-header { text-align: center; margin-bottom: 24px; }
.login-logo {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 40px; height: 40px;
  background: var(--accent);
  border-radius: 8px;
  font-weight: 700;
  font-size: 16px;
  color: #fff;
  margin-bottom: 12px;
}
.login-title { font-size: 20px; font-weight: 700; }
.login-sub { color: var(--text-muted); font-size: 13px; margin-top: 4px; }
</style>
