import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

export const AUTO_REFRESH_MS = 5 * 60_000

/**
 * Tracks when a view's data was last loaded and optionally reloads it every
 * 5 minutes. Pauses while the tab is hidden; on return, reloads if stale.
 * The on/off choice is remembered per view in localStorage.
 */
export function useAutoRefresh(load: () => Promise<boolean | void>, storageKey: string) {
  const lastUpdated = ref<Date | null>(null)
  const auto = ref(localStorage.getItem(`autoRefresh:${storageKey}`) !== '0')
  let timer: number | null = null

  async function run() {
    const ok = await load()
    if (ok !== false) lastUpdated.value = new Date()
  }

  function stop() {
    if (timer !== null) { window.clearInterval(timer); timer = null }
  }

  function start() {
    stop()
    if (auto.value && document.visibilityState === 'visible') {
      timer = window.setInterval(run, AUTO_REFRESH_MS)
    }
  }

  function onVisibility() {
    if (document.visibilityState !== 'visible') { stop(); return }
    const age = lastUpdated.value ? Date.now() - lastUpdated.value.getTime() : Infinity
    if (auto.value && age >= AUTO_REFRESH_MS) run()
    start()
  }

  watch(auto, v => {
    localStorage.setItem(`autoRefresh:${storageKey}`, v ? '1' : '0')
    start()
  })

  onMounted(() => {
    document.addEventListener('visibilitychange', onVisibility)
    start()
  })
  onBeforeUnmount(() => {
    stop()
    document.removeEventListener('visibilitychange', onVisibility)
  })

  return { lastUpdated, auto, run }
}
