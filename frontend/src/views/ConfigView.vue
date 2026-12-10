<script setup lang="ts">
import { ref } from 'vue'
import AppLayout from '../components/AppLayout.vue'
import LinksTab from '../components/config/LinksTab.vue'
import ListenersTab from '../components/config/ListenersTab.vue'
import RoutersTab from '../components/config/RoutersTab.vue'
import UsersTab from '../components/config/UsersTab.vue'
import SettingsTab from '../components/config/SettingsTab.vue'
import AuditTab from '../components/config/AuditTab.vue'

const tab = ref<'links' | 'routers' | 'listeners' | 'users' | 'settings' | 'audit'>('links')
</script>

<template>
  <AppLayout>
    <div class="page-header">
      <span class="page-title">Configuração</span>
    </div>
    <div class="tabs">
      <span class="tab" :class="{ active: tab === 'links' }" @click="tab = 'links'">Links monitorados</span>
      <span class="tab" :class="{ active: tab === 'routers' }" @click="tab = 'routers'">Roteadores</span>
      <span class="tab" :class="{ active: tab === 'listeners' }" @click="tab = 'listeners'">Listeners</span>
      <span class="tab" :class="{ active: tab === 'users' }" @click="tab = 'users'">Usuários</span>
      <span class="tab" :class="{ active: tab === 'settings' }" @click="tab = 'settings'">Retenção e sistema</span>
      <span class="tab" :class="{ active: tab === 'audit' }" @click="tab = 'audit'">Auditoria</span>
    </div>
    <LinksTab v-if="tab === 'links'" />
    <RoutersTab v-if="tab === 'routers'" />
    <ListenersTab v-if="tab === 'listeners'" />
    <UsersTab v-if="tab === 'users'" />
    <SettingsTab v-if="tab === 'settings'" />
    <AuditTab v-if="tab === 'audit'" />
  </AppLayout>
</template>
