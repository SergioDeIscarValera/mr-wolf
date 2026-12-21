import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { Recent } from '@/components/Recent'
import type { SessionInfo } from '@/contracts.gen'

afterEach(cleanup)

const PROJECTS = [{ name: 'car' }, { name: 'boat', archived: true }]
const session = (id: string, more: Partial<SessionInfo> = {}): SessionInfo => ({
  id,
  project: 'car',
  state: 'idle',
  title: id,
  active_at: Date.now() / 1000 - 120,
  ...more,
})

test('the last five at work are there to go on with, and nothing put away is', () => {
  const chosen = vi.fn()
  const sessions = [
    session('one', { waiting: true }),
    session('kept', { archived: true }),
    session('sunk', { project: 'boat' }),
    ...['two', 'three', 'four', 'five', 'six'].map((id) => session(id)),
  ]
  render(<Recent projects={PROJECTS} sessions={sessions} onSelect={chosen} />)
  const rows = screen.getAllByRole('button')
  expect(rows.map((row) => row.textContent)).toEqual([
    'Waiting for your answeronecar2 min. ago',
    ...['two', 'three', 'four', 'five'].map((id) => `${id}car2 min. ago`),
  ])
  fireEvent.click(rows[1])
  expect(chosen).toHaveBeenCalledWith('two')
})

test('with nothing to go on with there is no list', () => {
  const { container } = render(<Recent projects={PROJECTS} sessions={[session('kept', { archived: true })]} onSelect={vi.fn()} />)
  expect(container.innerHTML).toBe('')
})
