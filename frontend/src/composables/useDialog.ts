import { shallowRef } from 'vue'

export interface DialogRequest {
  title: string
  message: string
  confirmText: string
  cancelText: string | null // null → alert (single button)
  danger: boolean
  resolve: (ok: boolean) => void
}

/** Single app-wide dialog slot, rendered by <DialogHost> in App.vue. */
export const currentDialog = shallowRef<DialogRequest | null>(null)

function open(req: Omit<DialogRequest, 'resolve'>): Promise<boolean> {
  return new Promise(resolve => {
    currentDialog.value?.resolve(false)
    currentDialog.value = {
      ...req,
      resolve: ok => { currentDialog.value = null; resolve(ok) },
    }
  })
}

export function confirmDialog(opts: { title: string; message: string; confirmText?: string; danger?: boolean }): Promise<boolean> {
  return open({
    title: opts.title,
    message: opts.message,
    confirmText: opts.confirmText ?? 'Confirmar',
    cancelText: 'Cancelar',
    danger: opts.danger ?? false,
  })
}

export function alertDialog(opts: { title: string; message: string }): Promise<boolean> {
  return open({ title: opts.title, message: opts.message, confirmText: 'OK', cancelText: null, danger: false })
}
