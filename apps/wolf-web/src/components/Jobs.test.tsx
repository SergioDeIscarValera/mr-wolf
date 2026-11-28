import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { Jobs } from '@/components/Jobs'
import type { Job, SessionInfo } from '@/contracts.gen'

afterEach(cleanup)

const job = (id: string, name: string, more: Partial<Job> = {}): Job => ({
  id,
  name,
  project: 'car',
  prompt: 'Check the oil.',
  schedule: '0 9 * * *',
  ...more,
})
const JOBS = [
  job('j1', 'Morning', { next_at: 1_800_000_000, last_at: 1_799_990_000, last_session: 's1' }),
  job('j2', 'Evening', { paused: true, last_at: 1_799_990_000, last_session: 'gone' }),
  job('j3', 'Once'),
]
const SESSIONS: SessionInfo[] = [{ id: 's1', project: 'car', state: 'idle' }]

function jobs(list = JOBS) {
  const on = { onSelect: vi.fn(), onPause: vi.fn(), onDelete: vi.fn() }
  render(<Jobs jobs={list} sessions={SESSIONS} {...on} />)
  const row = (name: string) => screen.getByRole('heading', { name }).closest('li') as HTMLElement
  return { ...on, row }
}

test('each job says when it runs next, or that it is paused or over', () => {
  const { row } = jobs()
  expect(within(row('Morning')).getByText(/^Next run: /)).toBeTruthy()
  expect(within(row('Evening')).getByText('Paused')).toBeTruthy()
  expect(within(row('Once')).getByText('It will not run again')).toBeTruthy()
  expect(within(row('Once')).queryByText(/^Last run/)).toBeNull()
})

test('the last run leads to its session while that session is still open', async () => {
  const { row, onSelect } = jobs()
  await userEvent.click(within(row('Morning')).getByRole('button', { name: /^Last run: / }))
  expect(onSelect).toHaveBeenCalledWith('s1')
  expect(within(row('Evening')).queryByRole('button', { name: /^Last run/ })).toBeNull()
  expect(within(row('Evening')).getByText(/^Last run: /)).toBeTruthy()
})

test('a job is paused or resumed at once, and deleted only after asking', async () => {
  const user = userEvent.setup()
  const { row, onPause, onDelete } = jobs()
  await user.click(within(row('Morning')).getByRole('button', { name: 'Pause' }))
  await user.click(within(row('Evening')).getByRole('button', { name: 'Resume' }))
  expect(onPause.mock.calls).toEqual([[JOBS[0], true], [JOBS[1], false]])

  await user.click(screen.getByRole('button', { name: 'Delete Morning' }))
  expect(onDelete).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: 'Delete it' }))
  expect(onDelete).toHaveBeenCalledWith(JOBS[0])
})

test('with nothing scheduled it says so, and how a job is made', () => {
  jobs([])
  expect(screen.getByText('Nothing is scheduled.')).toBeTruthy()
  expect(screen.getByText(/Tell the agent in any chat/)).toBeTruthy()
})
