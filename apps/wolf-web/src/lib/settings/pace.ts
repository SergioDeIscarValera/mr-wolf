import type { UsageStatus, WindowLimit } from '@/contracts.gen'

interface Kind {
  seconds: number
  /** What is there from its first moment, when it begins to be earned. */
  first: number
}

const HOUR = 3600
const DAY = 24 * HOUR
const KINDS: Record<string, Kind> = {
  five_hour: { seconds: 5 * HOUR, first: HOUR },
  seven_day: { seconds: 7 * DAY, first: DAY },
}

/** The head start a window gets when it begins to be earned: one hour of five, one day of seven. */
export const firstHeadStart = (name: string) => (KINDS[name] ? KINDS[name].first / KINDS[name].seconds : 1 / 7)

/** The share of the account that may be spent with `gone` of the window gone by, from 0 to 1. */
export const allowed = ({ limit, head_start }: WindowLimit, gone: number) => limit * Math.min(1, gone + (head_start ?? 1))

/** From when to when a window goes, in seconds since 1970. */
export interface Stretch {
  from: number
  to: number
}

/** The window under way; nothing while there is none, or its length is unknown. */
export function stretch(name: string, usage?: UsageStatus): Stretch | undefined {
  const to = usage?.usage?.windows[name]?.resets_at
  return to && KINDS[name] ? { from: to - KINDS[name].seconds, to } : undefined
}

/** How much of it has gone by at `now`, from 0 to 1. */
export const gone = (under: Stretch | undefined, now: number) =>
  under && Math.min(1, Math.max(0, (now - under.from) / (under.to - under.from)))

/** When the sessions, stopped by what is spent, may spend again: once enough is freed, or at the reset. */
export function free({ limit, head_start }: WindowLimit, used: number, { from, to }: Stretch): number {
  if (!head_start || used >= limit) return to
  return Math.min(to, from + (used / limit - head_start) * (to - from))
}
