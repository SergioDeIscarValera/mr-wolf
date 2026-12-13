import { expect, test } from 'vitest'
import type { Analytics } from '@/contracts.gen'
import { city } from '@/lib/analytics/city'
import { daysBetween } from '@/lib/analytics/slice'

const at = (day: number, hour: number) => new Date(2026, 0, day, hour).getTime() / 1000
const spend = (hour: number, model: string, output: number) => ({ hour, project: 'car', model, replies: 1, tokens: { input: 0, output, cache_read: 0, cache_write: 0 } })
const DATA = {
  tokens: [spend(at(5, 9), 'opus', 10), spend(at(5, 9), 'haiku', 30), spend(at(6, 22), 'opus', 5), spend(at(9, 1), 'opus', 1)],
  tools: [{ hour: at(5, 9), project: 'car', tool: 'Bash', calls: 4, errors: 0 }],
} as unknown as Analytics

test('an hour of work stands on its day and its hour, named after the model that spent most, and work outside the days shown stands nowhere', () => {
  const blocks = city(DATA, daysBetween(at(5, 0), at(6, 23)))
  expect(blocks).toHaveLength(2)
  expect(blocks[0]).toMatchObject({ day: 0, hour: 9, tokens: 40, calls: 4, model: 'haiku' })
  expect(blocks[1]).toMatchObject({ day: 1, hour: 22, tokens: 5, model: 'opus' })
})

test('the blocks nearest the back corner come first, so the front ones are painted over them', () => {
  const blocks = city(DATA, daysBetween(at(5, 0), at(9, 23)))
  expect(blocks.map(({ day, hour }) => `${day}:${hour}`)).toEqual(['4:1', '0:9', '1:22'])
})
