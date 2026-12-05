import { expect, test } from 'vitest'
import { lasted } from '@/lib/time'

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
