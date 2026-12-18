<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  lastUpdated: Date | null
  loading: boolean
}>()
const auto = defineModel<boolean>('auto', { required: true })
const emit = defineEmits<{ refresh: [] }>()

// e.g. "GMT-3" — the charts use the browser's local time
const tzLabel = (() => {
  const part = new Intl.DateTimeFormat('pt-BR', { timeZoneName: 'short' })
    .formatToParts(new Date()).find(p => p.type === 'timeZoneName')
  return part?.value ?? ''
})()

const updatedText = computed(() => {
  if (props.loading) return 'Atualizando…'
  if (!props.lastUpdated) return 'Ainda não carregado'
  const hm = props.lastUpdated.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
  return `Atualizado às ${hm}`
})
</script>

<template>
  <div class="refresh-status" :class="{ 'is-loading': loading }">
    <span class="refresh-status__text" aria-live="polite">{{ updatedText }}</span>
    <span v-if="tzLabel" class="refresh-status__tz" :title="`Horários exibidos no fuso local do navegador (${tzLabel})`">{{ tzLabel }}</span>
    <button
      type="button"
      class="refresh-status__btn"
      :disabled="loading"
      title="Atualizar agora"
      aria-label="Atualizar agora"
      @click="emit('refresh')"
    >
      <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" :class="{ spin: loading }">
        <path d="M13.5 8a5.5 5.5 0 1 1-1.61-3.89" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
        <path d="M13.5 2.5v3h-3" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
      </svg>
    </button>
    <label class="refresh-status__auto" title="Recarregar os dados a cada 5 minutos">
      <input v-model="auto" type="checkbox" />
      auto 5 min
    </label>
  </div>
</template>

<style scoped>
.refresh-status { display: inline-flex; align-items: center; gap: 8px; font-size: 12px; color: var(--text-muted); white-space: nowrap; }
.refresh-status__text { font-variant-numeric: tabular-nums; }
.refresh-status.is-loading .refresh-status__text { color: var(--accent); }
.refresh-status__tz { font-size: 11px; padding: 1px 6px; border: 1px solid var(--border); border-radius: 10px; }
.refresh-status__btn {
  display: inline-flex; align-items: center; justify-content: center;
  width: 26px; height: 26px; padding: 0;
  background: var(--surface2); color: var(--text-muted);
  border: 1px solid var(--border); border-radius: var(--radius);
}
.refresh-status__btn:hover:not(:disabled) { color: var(--text); background: var(--border); }
.refresh-status__btn:disabled { cursor: default; opacity: 0.7; }
.refresh-status__auto { display: inline-flex; align-items: center; gap: 4px; margin: 0; font-size: 12px; color: var(--text-muted); cursor: pointer; }
.refresh-status__auto input { margin: 0; accent-color: var(--accent); }
.spin { animation: spin 0.9s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .spin { animation: none; } }
</style>
