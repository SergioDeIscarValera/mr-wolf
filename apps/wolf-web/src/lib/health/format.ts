import { cached } from '@/lib/analytics/format'

const UNITS = ['B', 'KB', 'MB', 'GB', 'TB'] as const

const fine = cached((lang) => new Intl.NumberFormat(lang, { maximumFractionDigits: 1 }))
const round = cached((lang) => new Intl.NumberFormat(lang, { maximumFractionDigits: 0 }))
const percentage = cached((lang) => new Intl.NumberFormat(lang, { style: 'percent', maximumFractionDigits: 0 }))

/** Bytes in the unit a person reads them in, counted in powers of 1024 as memory is. */
export function bytes(value: number): string {
  let unit = 0
  while (value >= 1024 && unit < UNITS.length - 1) {
    value /= 1024
    unit += 1
  }
  return `${(value < 10 && unit > 0 ? fine() : round()).format(value)} ${UNITS[unit]}`
}

export const rate = (value: number) => `${bytes(value)}/s`

/** A share of the whole, or of one core: a process on four cores is at 400 %. */
export const share = (value: number) => percentage().format(value)

export const degrees = (value: number) => `${round().format(value)} °C`

/** How long the machine has been up: days and hours, or hours and minutes. */
export function uptime(seconds: number): string {
  const [days, hours, minutes] = [Math.floor(seconds / 86400), Math.floor(seconds / 3600) % 24, Math.floor(seconds / 60) % 60]
  if (days > 0) return `${days}d ${hours}h`
  if (hours > 0) return `${hours}h ${minutes}m`
  return `${minutes}m`
}

/** How alarming a share of something is: the colour of its bar. */
export type Level = 'calm' | 'warning' | 'critical'

export const level = (value: number, warning = 0.75, critical = 0.9): Level =>
  value >= critical ? 'critical' : value >= warning ? 'warning' : 'calm'

/** How each level is drawn: the fill of a bar, the colour of a number, the stroke of a line. */
export const TONES: Record<Level, { fill: string; text: string; stroke: string }> = {
  calm: { fill: 'bg-primary', text: 'text-foreground', stroke: 'var(--primary)' },
  warning: { fill: 'bg-warning', text: 'text-warning', stroke: 'var(--warning)' },
  critical: { fill: 'bg-destructive', text: 'text-destructive', stroke: 'var(--destructive)' },
}
