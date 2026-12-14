import { expect, test } from 'vitest'
import { bytes, level, uptime } from '@/lib/health/format'

test('bytes go up in powers of 1024 and keep a decimal while small', () => {
  expect(bytes(512)).toBe('512 B')
  expect(bytes(1536)).toBe('1.5 KB')
  expect(bytes(7.4 * 2 ** 30)).toBe('7.4 GB')
  expect(bytes(300 * 2 ** 20)).toBe('300 MB')
})

test('the machine is up for days and hours, or hours and minutes', () => {
  expect(uptime(13 * 86400 + 4 * 3600 + 59)).toBe('13d 4h')
  expect(uptime(2 * 3600 + 5 * 60)).toBe('2h 5m')
})

test('a share is calm, then a warning, then critical', () => {
  expect([0.5, 0.8, 0.95].map((value) => level(value))).toEqual(['calm', 'warning', 'critical'])
})
