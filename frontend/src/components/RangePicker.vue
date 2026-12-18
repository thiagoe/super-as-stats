<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { RANGE_LABELS } from '../composables/chartUtils'
import {
  PRESETS, resolveRange, toInputValue, validateCustom,
  type Preset, type TimeRange,
} from '../composables/timeRange'

const props = defineProps<{
  range: TimeRange
  canGoBack: boolean
}>()
const emit = defineEmits<{
  preset: [p: Preset]
  custom: [from: Date, to: Date]
  back: []
}>()

const open = ref(false)
const fromVal = ref('')
const toVal = ref('')
const err = ref('')
const root = ref<HTMLElement | null>(null)
const fromInput = ref<HTMLInputElement | null>(null)

function openPicker() {
  const r = resolveRange(props.range)
  fromVal.value = toInputValue(r.from)
  toVal.value = toInputValue(r.to)
  err.value = ''
  open.value = true
  nextTick(() => fromInput.value?.focus())
}

function apply() {
  const from = new Date(fromVal.value)
  let to = new Date(toVal.value)
  if (!Number.isNaN(to.getTime()) && to.getTime() > Date.now()) to = new Date() // no empty future
  const problem = validateCustom(from, to)
  if (problem) { err.value = problem; return }
  open.value = false
  emit('custom', from, to)
}

function onDocClick(e: MouseEvent) {
  if (root.value && !root.value.contains(e.target as Node)) open.value = false
}
watch(open, v => {
  if (v) document.addEventListener('mousedown', onDocClick)
  else document.removeEventListener('mousedown', onDocClick)
})
onBeforeUnmount(() => document.removeEventListener('mousedown', onDocClick))
</script>

<template>
  <div ref="root" class="range-picker">
    <button
      v-if="canGoBack"
      type="button"
      class="range-btn range-back"
      title="Voltar ao intervalo anterior"
      @click="emit('back')"
    >
      <svg viewBox="0 0 12 12" width="11" height="11" aria-hidden="true"><path d="M7.5 2.5 4 6l3.5 3.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" /></svg>
      Voltar
    </button>
    <div class="range-tabs" role="group" aria-label="Período">
      <button
        v-for="p in PRESETS"
        :key="p"
        type="button"
        class="range-btn"
        :class="{ active: range.kind === 'preset' && range.preset === p }"
        :aria-pressed="range.kind === 'preset' && range.preset === p"
        @click="emit('preset', p)"
      >{{ RANGE_LABELS[p] }}</button>
      <button
        type="button"
        class="range-btn"
        :class="{ active: range.kind === 'custom' }"
        :aria-expanded="open"
        aria-haspopup="dialog"
        @click="open ? (open = false) : openPicker()"
      >Personalizado…</button>
    </div>

    <form v-if="open" class="range-pop" role="dialog" aria-label="Intervalo personalizado" @submit.prevent="apply" @keydown.esc="open = false">
      <div class="range-pop__row">
        <label for="rp-from">De</label>
        <input id="rp-from" ref="fromInput" v-model="fromVal" type="datetime-local" required />
      </div>
      <div class="range-pop__row">
        <label for="rp-to">Até</label>
        <input id="rp-to" v-model="toVal" type="datetime-local" required />
      </div>
      <p v-if="err" class="range-pop__err" role="alert">{{ err }}</p>
      <p class="range-pop__hint">Dica: arraste sobre um gráfico para dar zoom num trecho.</p>
      <div class="range-pop__actions">
        <button type="button" class="btn-secondary btn-sm" @click="open = false">Cancelar</button>
        <button type="submit" class="btn-primary btn-sm">Aplicar</button>
      </div>
    </form>
  </div>
</template>

<style scoped>
.range-picker { position: relative; display: flex; align-items: center; gap: 8px; }
.range-tabs { display: flex; gap: 4px; }
.range-btn { padding: 5px 12px; font-size: 12px; background: var(--surface2); color: var(--text-muted); border: 1px solid var(--border); border-radius: var(--radius); cursor: pointer; transition: background 0.15s, color 0.15s; }
.range-btn:hover { color: var(--text); background: var(--border); }
.range-btn.active { background: var(--accent); color: #fff; border-color: var(--accent); }
.range-back { display: inline-flex; align-items: center; gap: 4px; color: var(--text); }

.range-pop {
  position: absolute; top: calc(100% + 6px); right: 0; z-index: 40;
  width: 300px; padding: 14px;
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  box-shadow: 0 8px 24px rgba(19, 37, 44, 0.16);
}
.range-pop__row { display: grid; grid-template-columns: 36px 1fr; align-items: center; gap: 8px; margin-bottom: 8px; }
.range-pop__row label { margin: 0; font-size: 12px; }
.range-pop__row input { width: 100%; }
.range-pop__err { color: var(--danger); font-size: 12px; margin: 2px 0 6px; }
.range-pop__hint { color: var(--text-muted); font-size: 11px; margin: 4px 0 10px; }
.range-pop__actions { display: flex; justify-content: flex-end; gap: 8px; }
</style>
