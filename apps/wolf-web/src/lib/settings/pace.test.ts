import { expect, test } from 'vitest'
import { allowed, free, gone, stretch } from '@/lib/settings/pace'

const NOW = 1_800_000_000
const DAY = 86_400

test('what may be spent grows from the head start and stops at the limit', () => {
  const week = { limit: 0.7, head_start: 1 / 7 }
  expect(allowed(week, 0)).toBeCloseTo(0.1)
  expect(allowed(week, 3 / 7)).toBeCloseTo(0.4)
  expect(allowed(week, 1)).toBeCloseTo(0.7)
  expect(allowed({ limit: 0.7 }, 0)).toBeCloseTo(0.7)
})

test('a window is as far along as its reset says, and nowhere until it starts', () => {
  const usage = (resets_at?: number) => ({ usage: { windows: { seven_day: { used: 0, resets_at } } }, limits: {}, ceilings: {} })
  expect(gone(stretch('seven_day', usage(NOW + 2 * DAY)), NOW)).toBeCloseTo(5 / 7)
  expect(gone(stretch('seven_day', usage(NOW - DAY)), NOW)).toBe(1)
  expect(gone(stretch('seven_day', usage()), NOW)).toBeUndefined()
  expect(gone(stretch('seven_day', undefined), NOW)).toBeUndefined()
})

test('sessions stopped go on once enough is freed, and at the reset when the whole limit is spent', () => {
  const week = { from: NOW, to: NOW + 7 * DAY }
  expect(free({ limit: 0.7, head_start: 1 / 7 }, 0.4, week)).toBeCloseTo(NOW + 3 * DAY)
  expect(free({ limit: 0.7, head_start: 1 / 7 }, 0.7, week)).toBe(week.to)
  expect(free({ limit: 0.7 }, 0.75, week)).toBe(week.to)
})
