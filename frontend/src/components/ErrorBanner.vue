<script setup lang="ts">
defineProps<{ message: string; stale?: boolean }>()
const emit = defineEmits<{ retry: [] }>()
</script>

<template>
  <div class="error-banner" role="alert">
    <div class="error-banner__text">
      <strong>{{ message }}</strong>
      <span v-if="stale" class="error-banner__note">Os dados abaixo são da última atualização bem-sucedida.</span>
    </div>
    <button type="button" class="btn-secondary btn-sm" @click="emit('retry')">Tentar novamente</button>
  </div>
</template>

<style scoped>
.error-banner {
  display: flex; align-items: center; justify-content: space-between; gap: 16px;
  padding: 10px 14px; margin-bottom: 10px;
  background: rgba(188, 72, 50, 0.08);
  border: 1px solid rgba(188, 72, 50, 0.35);
  border-radius: var(--radius);
  font-size: 13px; color: #8f3524;
}
.error-banner__text { display: flex; flex-direction: column; gap: 2px; }
.error-banner__text strong { font-weight: 600; }
.error-banner__note { font-size: 12px; color: var(--text-muted); }
</style>
