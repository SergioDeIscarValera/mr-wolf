import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { AnalyticsView } from '@/components/analytics/AnalyticsView'
import type { Analytics } from '@/contracts.gen'
import { api } from '@/lib/api'

const NOW = Date.now() / 1000
const HOUR = 3600
const hour = (ago: number) => Math.floor((NOW - ago * HOUR) / HOUR) * HOUR
const turn = (session: string, project: string, ago: number) =>
  ({ session, project, model: 'claude-opus-5-5', at: NOW - ago * HOUR, seconds: 90, outcome: 'completed', tools: 3, sender: 'person' }) as const
const ANALYTICS: Analytics = {
  generated_at: NOW,
  sessions: [
    { id: 's1', project: 'car', title: 'Clean the car' },
    { id: 's2', project: 'van', title: 'Fix the van' },
  ],
  turns: [turn('s1', 'car', 1), turn('s2', 'van', 24 * 20)],
  tokens: [{ hour: hour(1), project: 'car', model: 'claude-opus-5-5', replies: 4, tokens: { input: 10, output: 900, cache_read: 9000, cache_write: 90 } }],
  tools: [{ hour: hour(1), project: 'car', tool: 'Bash', calls: 7, errors: 1 }],
  files: [{ hour: hour(1), project: 'car', extension: 'py', written: 2, edited: 5 }],
  commits: [{ hour: hour(2), project: 'car', wolf: true, commits: 3, added: 120, removed: 30 }],
  pulls: [{ session: 's1', project: 'car', at: NOW - HOUR, url: 'https://github.com/o/car/pull/7' }],
}

afterEach(cleanup)

beforeEach(() => {
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} })
  vi.spyOn(api, 'analytics').mockResolvedValue(ANALYTICS)
})

test('every chart stands under its title card, with the headline numbers above them', async () => {
  render(<AnalyticsView />)
  for (const title of ['Token city', 'Token river', 'The podium', 'The clock', 'The arsenal', 'Seismograph', 'Currents']) {
    expect(await screen.findByRole('region', { name: title })).toBeTruthy()
  }
  expect(screen.getByText('90% read from the cache')).toBeTruthy()
})

test('the range picked is the one shown, and it is remembered', async () => {
  const user = userEvent.setup()
  render(<AnalyticsView />)
  await user.click(await screen.findByRole('radio', { name: '7 days' }))
  expect(screen.getByRole('radio', { name: '7 days' }).getAttribute('aria-checked')).toBe('true')
  expect(localStorage.getItem('wolf.analytics.range')).toBe('"week"')
})
