import { expect, test } from 'vitest'
import type { Analytics } from '@/contracts.gen'
import { posterOf } from '@/lib/analytics/poster'
import { dayOf } from '@/lib/analytics/slice'

const NOON = new Date(2026, 11, 28, 12).getTime() / 1000
const spent = (model: string, output: number) =>
  ({ hour: NOON, project: 'secret-car', person: 'mia', model, replies: 1, tokens: { input: 0, output, cache_read: output, cache_write: 0 } })
const DATA: Analytics = {
  generated_at: NOON,
  sessions: [{ id: 's1', project: 'secret-car', title: 'Clean the secret car' }],
  turns: [{ session: 's1', project: 'secret-car', person: 'mia', model: 'claude-opus-5-5', at: NOON, seconds: 3700, outcome: 'completed', tools: 1, sender: 'person' }],
  tokens: [spent('claude-opus-5-5', 300), spent('claude-sonnet-5-5', 100), ...['a', 'b', 'c'].map((model) => spent(model, 1))],
  tools: [],
  files: [{ hour: NOON, project: 'secret-car', extension: 'py', written: 2, edited: 5 }],
  commits: [
    { hour: NOON, project: 'secret-car', wolf: true, commits: 3, added: 1200, removed: 30 },
    { hour: NOON, project: 'secret-car', wolf: false, commits: 9, added: 9000, removed: 0 },
  ],
  pulls: [1, 1, 2].map((number) => ({ session: 's1', project: 'secret-car', at: NOON, url: `https://github.com/o/secret-car/pull/${number}` })),
}
const days = [dayOf(NOON - 24 * 3600), dayOf(NOON)]
const poster = posterOf({ data: DATA, days, models: new Map([['claude-opus-5-5', 'gold']]), range: 'week' })

test('a poster says the numbers of its slice, with the work of Mr. Wolf and not that of others', () => {
  expect(poster.period).toBe('Last 7 days')
  expect(poster.dates.replaceAll(/\s/g, ' ')).toBe('Dec 27 – 28, 2026')
  expect(poster.tokens).toBe('806')
  expect(poster.cached).toBe('50% read from the cache')
  expect(Object.fromEntries(poster.facts.map(({ label, value }) => [label, value]))).toEqual({
    'Agent time': '1h 01m',
    Turns: '1',
    Commits: '3',
    'Lines added': '1.2K',
    'Pull requests': '2',
    'Files touched': '7',
  })
})

test('a poster names the models that spent the most, and only as many as fit', () => {
  expect(poster.models).toHaveLength(4)
  expect(poster.models[0]).toEqual({ name: 'Opus 5.5', share: '74%', hue: 'gold' })
})

test('a poster is for strangers: it holds no project, no person and no title of a session', () => {
  expect(JSON.stringify(poster)).not.toMatch(/secret|mia/)
})
