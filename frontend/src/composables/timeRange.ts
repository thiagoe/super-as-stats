import { RANGE_HOURS, RANGE_WINDOW_LABEL } from './chartUtils'

export type Preset = '24h' | '7d' | '30d' | '90d'
export const PRESETS: Preset[] = ['24h', '7d', '30d', '90d']

/** A preset rolls with "now"; a custom range is a fixed window (zoom or date picker). */
export type TimeRange =
  | { kind: 'preset'; preset: Preset }
  | { kind: 'custom'; from: Date; to: Date }

/** Shortest window the UI lets you zoom into (data is in 5-minute buckets). */
export const MIN_SPAN_MS = 30 * 60_000
/** Longest custom window: the daily rollup keeps 5 years. */
export const MAX_SPAN_MS = 5 * 365 * 86_400_000

export function presetRange(p: Preset): TimeRange {
  return { kind: 'preset', preset: p }
}

/** Concrete from/to for a request; presets are recomputed from the current time. */
export function resolveRange(r: TimeRange): { from: Date; to: Date; hours: number } {
  if (r.kind === 'custom') {
    return { from: r.from, to: r.to, hours: (r.to.getTime() - r.from.getTime()) / 3_600_000 }
  }
  const to = new Date()
  const hours = RANGE_HOURS[r.preset]
  return { from: new Date(to.getTime() - hours * 3_600_000), to, hours }
}

const fmtDayTime = (d: Date) =>
  d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' }) + ' ' +
  d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })

export function rangeLabel(r: TimeRange): string {
  if (r.kind === 'preset') return RANGE_WINDOW_LABEL[r.preset]
  const sameDay = r.from.toDateString() === r.to.toDateString()
  const end = sameDay
    ? r.to.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
    : fmtDayTime(r.to)
  return `${fmtDayTime(r.from)} – ${end}`
}

export function sameRange(a: TimeRange, b: TimeRange): boolean {
  if (a.kind === 'preset' && b.kind === 'preset') return a.preset === b.preset
  if (a.kind === 'custom' && b.kind === 'custom') {
    return a.from.getTime() === b.from.getTime() && a.to.getTime() === b.to.getTime()
  }
  return false
}

// ── URL (?range=7d  or  ?from=2026-12-18T08:00&to=2026-12-18T14:00, local time) ─
function toLocalParam(d: Date): string {
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`
}

export function rangeToQuery(r: TimeRange, defaultPreset: Preset = '24h'): Record<string, string> {
  if (r.kind === 'custom') return { from: toLocalParam(r.from), to: toLocalParam(r.to) }
  return r.preset === defaultPreset ? {} : { range: r.preset }
}

export function rangeFromQuery(q: Record<string, unknown>, defaultPreset: Preset = '24h'): TimeRange {
  const from = typeof q.from === 'string' ? new Date(q.from) : null
  const to = typeof q.to === 'string' ? new Date(q.to) : null
  if (from && to && validateCustom(from, to) === null) return { kind: 'custom', from, to }
  const preset = String(q.range ?? '') as Preset
  return presetRange(PRESETS.includes(preset) ? preset : defaultPreset)
}

/** null when valid, otherwise a message for the user. */
export function validateCustom(from: Date, to: Date): string | null {
  if (Number.isNaN(from.getTime()) || Number.isNaN(to.getTime())) return 'Informe data e hora de início e de fim.'
  const span = to.getTime() - from.getTime()
  if (span <= 0) return 'O fim precisa ser depois do início.'
  if (span < MIN_SPAN_MS) return 'O intervalo mínimo é de 30 minutos.'
  if (span > MAX_SPAN_MS) return 'O intervalo máximo é de 5 anos.'
  if (from.getTime() > Date.now()) return 'O início está no futuro.'
  return null
}

/** Value for <input type="datetime-local"> */
export function toInputValue(d: Date): string {
  return toLocalParam(d)
}
