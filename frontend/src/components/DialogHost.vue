<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { currentDialog } from '../composables/useDialog'

const confirmBtn = ref<HTMLButtonElement | null>(null)
const cancelBtn = ref<HTMLButtonElement | null>(null)

// Focus the safe choice: Cancel for destructive confirms, the main button otherwise
watch(currentDialog, async d => {
  if (!d) return
  await nextTick()
  ;(d.danger && cancelBtn.value ? cancelBtn.value : confirmBtn.value)?.focus()
})

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') currentDialog.value?.resolve(false)
}
</script>

<template>
  <div
    v-if="currentDialog"
    class="modal-overlay"
    @click.self="currentDialog.resolve(false)"
    @keydown="onKey"
  >
    <div class="modal dialog" role="alertdialog" aria-modal="true" aria-labelledby="dialog-title" aria-describedby="dialog-msg">
      <h2 id="dialog-title" class="modal-title">{{ currentDialog.title }}</h2>
      <p id="dialog-msg" class="dialog-msg">{{ currentDialog.message }}</p>
      <div class="modal-actions">
        <button
          v-if="currentDialog.cancelText"
          ref="cancelBtn"
          type="button"
          class="btn-secondary"
          @click="currentDialog.resolve(false)"
        >{{ currentDialog.cancelText }}</button>
        <button
          ref="confirmBtn"
          type="button"
          :class="currentDialog.danger ? 'btn-danger' : 'btn-primary'"
          @click="currentDialog.resolve(true)"
        >{{ currentDialog.confirmText }}</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.dialog { width: 420px; }
.dialog-msg { font-size: 13px; line-height: 1.55; white-space: pre-line; color: var(--text); }
</style>
