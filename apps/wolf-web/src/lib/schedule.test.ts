import { afterEach, expect, test, vi } from 'vitest'
import { describe } from '@/lib/schedule'

afterEach(() => vi.unstubAllGlobals())
const said = (schedule: string) => describe(schedule, (at) => `at ${at}`)

test.each([
  ['* * * * *', 'Every minute'],
  ['*/15 * * * *', 'Every 15 minutes'],
  ['5 * * * *', 'Every hour, at minute 05'],
  ['0 */6 * * *', 'Every 6 hours'],
  ['30 9 * * *', 'Every day at 09:30'],
  ['0 9 * * 1-5', 'Monday to Friday at 09:00'],
  ['0 3 * * 0', 'Every Sunday at 03:00'],
  ['0 3 * * 7', 'Every Sunday at 03:00'],
  ['0 8 * * 1,3,5', 'Monday, Wednesday, and Friday at 08:00'],
  ['0 0 1 * *', 'Day 1 of every month at 00:00'],
  ['0 10 25 12 *', 'Every year, December 25 at 10:00'],
])('%s reads as: %s', (schedule, words) => {
  expect(said(schedule)).toBe(words)
})

test('a single moment is said by the clock of whoever reads it', () => {
  expect(said('2027-01-15T10:00')).toBe(`Once, at ${new Date(2027, 0, 15, 10).getTime() / 1000}`)
})

test('a schedule with no plain words for it comes back as it was written', () => {
  for (const schedule of ['0 8-18/2 * * *', '0 0 15 * 5', '*/5 9-17 * * 1-5', 'whenever'])
    expect(said(schedule)).toBe(schedule)
})

test('it is said in the language of the reader', () => {
  vi.stubGlobal('navigator', { language: 'es-ES', languages: ['es-ES'] })
  expect(said('0 9 * * 1-5')).toBe('De lunes a viernes a las 09:00')
  expect(said('0 8 * * 1,3')).toBe('Lunes y miércoles a las 08:00')
  expect(said('0 10 25 12 *')).toBe('Cada año, el 25 de diciembre a las 10:00')
})
