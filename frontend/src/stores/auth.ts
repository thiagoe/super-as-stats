import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import axios from 'axios'

export const useAuthStore = defineStore('auth', () => {
  const accessToken = ref<string | null>(null)
  const username = ref<string | null>(null)
  const role = ref<string | null>(null)

  const isAuthenticated = computed(() => !!accessToken.value)
  const isAdmin = computed(() => role.value === 'admin')

  async function login(u: string, p: string) {
    const { data } = await axios.post('/api/auth/login', { username: u, password: p }, { withCredentials: true })
    accessToken.value = data.access_token
    await fetchMe()
  }

  async function refresh() {
    const { data } = await axios.post('/api/auth/refresh', {}, { withCredentials: true })
    accessToken.value = data.access_token
    await fetchMe()
  }

  async function fetchMe() {
    const { data } = await axios.get('/api/auth/me', {
      headers: { Authorization: `Bearer ${accessToken.value}` },
      withCredentials: true,
    })
    username.value = data.username
    role.value = data.role
  }

  async function logout() {
    try {
      await axios.post('/api/auth/logout', {}, {
        headers: { Authorization: `Bearer ${accessToken.value}` },
        withCredentials: true,
      })
    } catch { /* ignore */ }
    clear()
  }

  function clear() {
    accessToken.value = null
    username.value = null
    role.value = null
  }

  return { accessToken, username, role, isAuthenticated, isAdmin, login, refresh, fetchMe, logout, clear }
})
