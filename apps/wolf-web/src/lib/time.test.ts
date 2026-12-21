import { expect, test } from 'vitest'
import { ago, lasted } from '@/lib/time'

test('a length of time reads in its two largest units', () => {
  expect(lasted(0)).toBe('0s')
  expect(lasted(59.9)).toBe('59s')
  expect(lasted(60)).toBe('1m 00s')
  expect(lasted(427)).toBe('7m 07s')
  expect(lasted(3600 + 125)).toBe('1h 02m')
})

test('a clock a little ahead of the server reads no time, never less than none', () => {
  expect(lasted(-3)).toBe('0s')
})

test('how long ago is said in its largest unit, and a clock a little ahead says now', () => {
  const now = 1_000_000
  expect([5, -5, 60, 3599, 3600, 86_399, 86_400, 86_400 * 9].map((past) => ago(now - past, now))).toEqual([
    'now',
    'now',
    '1 min. ago',
    '59 min. ago',
    '1 hr. ago',
    '23 hr. ago',
    'yesterday',
    '9 days ago',
  ])
})
