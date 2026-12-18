<script setup lang="ts">
import { ref, watch, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import CollectorStatus from './CollectorStatus.vue'

const auth = useAuthStore()
const router = useRouter()
const menuOpen = ref(false)
const menuRoot = ref<HTMLElement | null>(null)

// Close the user menu on outside click or Esc
function onDocClick(e: MouseEvent) {
  if (menuRoot.value && !menuRoot.value.contains(e.target as Node)) menuOpen.value = false
}
function onDocKey(e: KeyboardEvent) {
  if (e.key === 'Escape') menuOpen.value = false
}
watch(menuOpen, open => {
  if (open) {
    document.addEventListener('click', onDocClick)
    document.addEventListener('keydown', onDocKey)
  } else {
    document.removeEventListener('click', onDocClick)
    document.removeEventListener('keydown', onDocKey)
  }
})
onBeforeUnmount(() => { menuOpen.value = false })

async function doLogout() {
  menuOpen.value = false
  await auth.logout()
  router.push('/login')
}

function goConfig() {
  menuOpen.value = false
  router.push('/config')
}
</script>

<template>
  <div class="layout">
    <header class="topbar">
      <div class="topbar-left">
        <span class="logo">Super-AS-Stats</span>
        <nav class="nav">
          <RouterLink to="/top-as" class="nav-link">Top AS</RouterLink>
          <RouterLink to="/ver-as" class="nav-link">Ver AS</RouterLink>
          <RouterLink to="/uso-do-link" class="nav-link">Uso do link</RouterLink>
        </nav>
      </div>
      <div ref="menuRoot" class="topbar-right">
        <CollectorStatus />
        <button
          type="button"
          class="user-menu"
          aria-haspopup="menu"
          :aria-expanded="menuOpen"
          @click="menuOpen = !menuOpen"
        >
          <span class="user-name">{{ auth.username }}</span>
          <span class="user-role badge" :class="auth.isAdmin ? 'badge-blue' : 'badge-gray'">{{ auth.role }}</span>
          <svg class="chevron" viewBox="0 0 10 6" width="10" height="6" aria-hidden="true"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" /></svg>
        </button>
        <div v-if="menuOpen" class="dropdown" role="menu">
          <button v-if="auth.isAdmin" role="menuitem" class="dropdown-item" @click="goConfig">Configuração</button>
          <button role="menuitem" class="dropdown-item danger" @click="doLogout">Sair</button>
        </div>
      </div>
    </header>
    <main class="content">
      <slot />
    </main>
  </div>
</template>

<style scoped>
.layout { display: flex; flex-direction: column; min-height: 100vh; }

.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
  height: 52px;
  background: var(--surface);
  border-bottom: 1px solid var(--border);
  flex-shrink: 0;
}

.topbar-left { display: flex; align-items: center; gap: 32px; }
.logo { font-weight: 700; font-size: 15px; color: var(--accent); letter-spacing: 0.5px; }

.nav { display: flex; gap: 4px; }
.nav-link {
  padding: 6px 12px;
  border-radius: var(--radius);
  color: var(--text-muted);
  font-size: 13px;
  transition: color 0.15s, background 0.15s;
}
.nav-link:hover { color: var(--text); background: var(--surface2); }
.nav-link.router-link-active { color: var(--text); background: var(--surface2); }

.topbar-right { position: relative; display: flex; align-items: center; gap: 12px; }
.user-menu {
  background: none;
  color: var(--text);
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  padding: 6px 10px;
  border-radius: var(--radius);
  transition: background 0.15s;
}
.user-menu:hover { background: var(--surface2); }
.user-name { font-size: 13px; }
.chevron { color: var(--text-muted); }

.dropdown {
  position: absolute;
  right: 0;
  top: calc(100% + 4px);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  min-width: 160px;
  z-index: 50;
  overflow: hidden;
}
.dropdown-item {
  display: block;
  width: 100%;
  padding: 9px 14px;
  text-align: left;
  background: none;
  color: var(--text);
  border-radius: 0;
  font-size: 13px;
}
.dropdown-item:hover { background: var(--surface2); }
.dropdown-item.danger { color: var(--danger); }

.content { flex: 1; padding: 24px; overflow-y: auto; }
</style>
