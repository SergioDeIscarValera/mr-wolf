import { language } from '@/lib/i18n'

/** A length of time as a clock reads it at a glance: 45s, 3m 07s, 1h 02m. */
export function lasted(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds))
  const [hours, minutes, rest] = [Math.floor(whole / 3600), Math.floor(whole / 60) % 60, whole % 60]
  const two = (count: number) => String(count).padStart(2, '0')
  if (hours > 0) return `${hours}h ${two(minutes)}m`
  if (minutes > 0) return `${minutes}m ${two(rest)}s`
  return `${rest}s`
}

const UNITS = [
  ['day', 86_400],
  ['hour', 3600],
  ['minute', 60],
] as const

/** How long before `now` it was, both in seconds since 1970, in its largest unit. */
export function ago(at: number, now: number): string {
  const said = new Intl.RelativeTimeFormat(language(), { numeric: 'auto', style: 'short' })
  for (const [unit, seconds] of UNITS) {
    const count = Math.floor((now - at) / seconds)
    if (count > 0) return said.format(-count, unit)
  }
  return said.format(0, 'second')
}
