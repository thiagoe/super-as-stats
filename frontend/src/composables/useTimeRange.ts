import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import {
  rangeFromQuery, sameRange, presetRange,
  type Preset, type TimeRange,
} from './timeRange'

/**
 * View time range (preset or custom) with an undo stack for zoom.
 * Reads the initial value from the URL; the view writes it back on change.
 */
export function useTimeRange(defaultPreset: Preset = '24h') {
  const route = useRoute()
  const range = ref<TimeRange>(rangeFromQuery(route.query, defaultPreset))
  const history = ref<TimeRange[]>([])

  function setRange(next: TimeRange) {
    if (sameRange(next, range.value)) return
    // Zooming/picking pushes history; choosing a preset starts over
    if (next.kind === 'custom') history.value = [...history.value, range.value].slice(-20)
    else history.value = []
    range.value = next
  }

  function back() {
    const prev = history.value[history.value.length - 1]
    if (!prev) return
    history.value = history.value.slice(0, -1)
    range.value = prev
  }

  function zoom(from: Date, to: Date) {
    setRange({ kind: 'custom', from, to })
  }

  const canGoBack = computed(() => history.value.length > 0)
  const activePreset = computed<Preset | null>(() => (range.value.kind === 'preset' ? range.value.preset : null))

  return { range, setRange, back, zoom, canGoBack, activePreset, selectPreset: (p: Preset) => setRange(presetRange(p)) }
}
