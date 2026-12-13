import type { Analytics, Tokens } from '@/contracts.gen'

export const RANGES = ['day', 'week', 'month', 'quarter', 'all'] as const
export type Range = (typeof RANGES)[number]

const HOUR = 3600
const SPANS: Record<Range, number> = {
  day: 24 * HOUR,
  week: 7 * 24 * HOUR,
  month: 30 * 24 * HOUR,
  quarter: 90 * 24 * HOUR,
  all: Infinity,
}

export interface Slice {
  range: Range
  /** One project, or every one when unset. */
  project?: string
}

/** The tables cut to what happened in the range, in the project asked for. */
export function sliced(analytics: Analytics, { range, project }: Slice, now = Date.now() / 1000): Analytics {
  const from = now - SPANS[range]
  const kept = <T extends { project: string }>(rows: T[], at: (row: T) => number) =>
    rows.filter((row) => at(row) + HOUR > from && (!project || row.project === project))
  const hourly = <T extends { project: string; hour: number }>(rows: T[]) => kept(rows, ({ hour }) => hour)
  const turns = kept(analytics.turns, ({ at }) => at)
  const active = new Set(turns.map(({ session }) => session))
  return {
    generated_at: analytics.generated_at,
    sessions: analytics.sessions.filter(({ id }) => active.has(id)),
    turns,
    tokens: hourly(analytics.tokens),
    tools: hourly(analytics.tools),
    files: hourly(analytics.files),
    commits: hourly(analytics.commits),
    pulls: kept(analytics.pulls, ({ at }) => at),
  }
}

export const tokenSum = ({ input, output, cache_read, cache_write }: Tokens) => input + output + cache_read + cache_write

/** The local midnight a moment falls in, in seconds: days as the person's own clock has them. */
export function dayOf(seconds: number): number {
  const day = new Date(seconds * 1000)
  day.setHours(0, 0, 0, 0)
  return day.getTime() / 1000
}

/** Every local day from the first to the last, none skipped, in seconds. */
export function daysBetween(first: number, last: number): number[] {
  const days: number[] = []
  for (const day = new Date(dayOf(first) * 1000); day.getTime() / 1000 <= last; day.setDate(day.getDate() + 1)) {
    days.push(day.getTime() / 1000)
  }
  return days
}

/** Adds up `value` of each row under its `key`, keys kept in the order first met. */
export function totalBy<T>(rows: T[], key: (row: T) => string, value: (row: T) => number): Map<string, number> {
  const totals = new Map<string, number>()
  for (const row of rows) totals.set(key(row), (totals.get(key(row)) ?? 0) + value(row))
  return totals
}

/** The keys from the greatest total down. */
export const ranked = (totals: Map<string, number>) =>
  [...totals].sort(([, one], [, other]) => other - one).map(([key]) => key)

export function groupBy<T, K>(rows: Iterable<T>, key: (row: T) => K): Map<K, T[]> {
  const groups = new Map<K, T[]>()
  for (const row of rows) {
    const group = groups.get(key(row))
    if (group) group.push(row)
    else groups.set(key(row), [row])
  }
  return groups
}
