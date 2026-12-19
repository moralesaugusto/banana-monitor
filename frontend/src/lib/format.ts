export function formatDuration(ms: number): string {
  const total = Math.max(0, Math.round(ms / 1000))
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  if (h > 0) return `${h}h ${m}m`
  return m > 0 ? `${m}m ${String(s).padStart(2, '0')}s` : `${s}s`
}

/** A pause in words: "1 hour", "90 minutes", "45 seconds". */
export function formatPause(seconds: number): string {
  const [size, unit] = seconds % 3600 === 0 ? [3600, 'hour'] : seconds % 60 === 0 ? [60, 'minute'] : [1, 'second']
  const count = seconds / size
  return `${count} ${unit}${count === 1 ? '' : 's'}`
}

/** A moment in the reader's own time: "today 8:20 AM", "yesterday 8:20 AM", otherwise with its date. */
export function formatWhen(iso: string, now = new Date()): string {
  const date = new Date(iso)
  const time = date.toLocaleTimeString(undefined, { timeStyle: 'short' })
  const yesterday = new Date(now)
  yesterday.setDate(now.getDate() - 1)
  if (date.toDateString() === now.toDateString()) return `today ${time}`
  if (date.toDateString() === yesterday.toDateString()) return `yesterday ${time}`
  return `${date.toLocaleDateString(undefined, { dateStyle: 'medium' })} ${time}`
}
