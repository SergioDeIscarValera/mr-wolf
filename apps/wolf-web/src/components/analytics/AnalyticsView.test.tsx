import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { AnalyticsView } from '@/components/analytics/AnalyticsView'
import type { Analytics } from '@/contracts.gen'
import { Crew } from '@/hooks/usePeople'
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

/** Scrolls to the chart of that title and to no other, on a screen 800 wide. */
let scrollTo: (title: string) => Promise<void>

afterEach(cleanup)

beforeEach(() => {
  const places = new Map<Element, (entries: object[]) => void>()
  vi.stubGlobal(
    'IntersectionObserver',
    class {
      observe: (place: Element) => void
      constructor(seen: (entries: object[]) => void) {
        this.observe = (place) => places.set(place, seen)
      }
      disconnect() {}
    },
  )
  scrollTo = async (title) => {
    const chart = await screen.findByRole('region', { name: title })
    act(() => {
      for (const [place, seen] of places) seen([{ isIntersecting: place.contains(chart) }])
    })
  }
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ width: 800 } as DOMRect)
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} })
  vi.spyOn(api, 'analytics').mockResolvedValue(ANALYTICS)
})

test('every chart stands under its title card, with the headline numbers above them', async () => {
  render(<AnalyticsView />)
  for (const title of ['Token city', 'Token river', 'The podium', 'The clock', 'The arsenal', 'Seismograph', 'Currents', 'The briefcase', 'The swarm']) {
    expect(await screen.findByRole('region', { name: title })).toBeTruthy()
  }
  expect(screen.getByText('90% read from the cache')).toBeTruthy()
})

test('a chart is drawn once it is scrolled to, at the width its card has', async () => {
  render(<AnalyticsView />)
  await scrollTo('The swarm')
  expect(screen.getAllByRole('img').map((chart) => [chart.getAttribute('aria-label'), chart.getAttribute('width')])).toEqual([['The swarm', '800']])
})

test('a chart shows its numbers as a table, and the range narrows every one of them', async () => {
  const user = userEvent.setup()
  render(<AnalyticsView />)
  await scrollTo('The swarm')
  const swarm = screen.getByRole('region', { name: 'The swarm' })
  await user.click(within(swarm).getByRole('button', { name: 'Show The swarm as a table' }))
  expect(within(swarm).getByText('car')).toBeTruthy()
  expect(within(swarm).getByText('van')).toBeTruthy()
  await user.click(screen.getByRole('radio', { name: '7 days' }))
  expect(within(swarm).queryByText('van')).toBeNull()
  expect(localStorage.getItem('wolf.analytics.range')).toBe('"week"')
})

test('the charts start with the work of the agents, not with the history a repository came with', async () => {
  const cloned = { hour: hour(24 * 160), project: 'car', wolf: false, commits: 9, added: 900, removed: 0 }
  vi.spyOn(api, 'analytics').mockResolvedValue({ ...ANALYTICS, commits: [...ANALYTICS.commits, cloned] })
  const user = userEvent.setup()
  render(<AnalyticsView />)
  await user.click(await screen.findByRole('radio', { name: 'All' }))
  await scrollTo('Token river')
  const river = screen.getByRole('region', { name: 'Token river' })
  await user.click(within(river).getByRole('button', { name: 'Show Token river as a table' }))
  const days = within(river).getAllByRole('row').length - 1
  expect(days).toBeGreaterThanOrEqual(20)
  expect(days).toBeLessThanOrEqual(22)
})

test('a chart out of sight waits to be drawn again until it is scrolled back to', async () => {
  const user = userEvent.setup()
  render(<AnalyticsView />)
  await scrollTo('The swarm')
  const swarm = screen.getByRole('region', { name: 'The swarm' })
  await user.click(within(swarm).getByRole('button', { name: 'Show The swarm as a table' }))
  await scrollTo('Token city')
  await user.click(screen.getByRole('radio', { name: '7 days' }))
  expect(within(swarm).getByText('van')).toBeTruthy()
  await scrollTo('The swarm')
  expect(within(swarm).queryByText('van')).toBeNull()
})

test('where several people spend, the last chapter ranks them, with what was spent out of sight', async () => {
  const user = userEvent.setup()
  const [spent] = ANALYTICS.tokens
  const tokens = (output: number) => ({ input: 0, output, cache_read: 0, cache_write: 0 })
  vi.mocked(api.analytics).mockResolvedValue({
    ...ANALYTICS,
    tokens: [
      { ...spent, person: 'admin', tokens: tokens(100) },
      { ...spent, project: '', person: 'm1', tokens: tokens(300) },
    ],
    turns: [{ ...ANALYTICS.turns[0], person: 'admin' }],
  })
  const winston = { id: 'admin', name: 'Winston' }
  render(
    <Crew value={{ me: winston, people: [winston, { id: 'm1', name: 'Mia' }] }}>
      <AnalyticsView />
    </Crew>,
  )
  const chapters = await screen.findAllByText(/^Chapter/)
  expect([chapters[0], chapters.at(-1)].map((chapter) => chapter?.parentElement?.textContent)).toEqual(['Chapter 01Token city', 'Chapter 10The crew'])
  await scrollTo('The crew')
  const crew = screen.getByRole('region', { name: 'The crew' })
  await waitFor(() => expect(within(crew).getAllByRole('listitem').at(-1)?.textContent).toContain('Winston10025%'))
  await user.click(within(crew).getByRole('button', { name: 'Show The crew as a table' }))
  const rows = within(crew).getAllByRole('row').slice(1)
  expect(rows.map((row) => [...row.children].map((cell) => cell.textContent))).toEqual([
    ['Mia', '300', '75%', '300', '0', '0s'],
    ['Winston', '100', '25%', '100', '1', '1m 30s'],
  ])
  await scrollTo('The podium')
  await user.click(screen.getByRole('button', { name: 'Show The podium as a table' }))
  expect(within(screen.getByRole('region', { name: 'The podium' })).getByText('Other projects')).toBeTruthy()
})
