import { expect, test } from 'vitest'
import type { Analytics } from '@/contracts.gen'
import { daysBetween, sliced } from '@/lib/analytics/slice'

const HOUR = 3600
const NOW = 1_800_000_000
const tokens = { input: 1, output: 2, cache_read: 3, cache_write: 4 }
const turn = (session: string, project: string, at: number) =>
  ({ session, project, model: 'claude-opus-5-5', at, seconds: 10, outcome: 'completed', tools: 1, sender: 'person' }) as const
const ANALYTICS: Analytics = {
  generated_at: NOW,
  sessions: [
    { id: 'old', project: 'car' },
    { id: 'new', project: 'van' },
  ],
  turns: [turn('old', 'car', NOW - 40 * 24 * HOUR), turn('new', 'van', NOW - HOUR)],
  tokens: [
    { hour: NOW - 40 * 24 * HOUR, project: 'car', model: 'm', replies: 1, tokens },
    { hour: NOW - 2 * HOUR, project: 'van', model: 'm', replies: 1, tokens },
  ],
  tools: [],
  files: [],
  commits: [{ hour: NOW - 30 * HOUR, project: 'car', wolf: true, commits: 1, added: 1, removed: 0 }],
  pulls: [],
}

test('a range keeps what happened within it, and the sessions that worked in it', () => {
  const day = sliced(ANALYTICS, { range: 'day' }, NOW)
  expect(day.turns.map(({ session }) => session)).toEqual(['new'])
  expect(day.sessions.map(({ id }) => id)).toEqual(['new'])
  expect(day.tokens).toHaveLength(1)
  expect(day.commits).toHaveLength(0)
  expect(sliced(ANALYTICS, { range: 'week' }, NOW).commits).toHaveLength(1)
  expect(sliced(ANALYTICS, { range: 'all' }, NOW).turns).toHaveLength(2)
})

test('a project keeps only its own rows', () => {
  const car = sliced(ANALYTICS, { range: 'all', project: 'car' }, NOW)
  expect(car.turns.map(({ project }) => project)).toEqual(['car'])
  expect(car.tokens.map(({ project }) => project)).toEqual(['car'])
})

test('the days between two moments are every local midnight, none skipped', () => {
  const start = new Date(2026, 2, 28, 15).getTime() / 1000
  const end = new Date(2026, 3, 1, 9).getTime() / 1000
  const days = daysBetween(start, end).map((at) => new Date(at * 1000).getDate())
  expect(days).toEqual([28, 29, 30, 31, 1])
})
