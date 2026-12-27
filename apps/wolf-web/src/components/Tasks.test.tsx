import { act, cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { afterEach, expect, test, vi } from 'vitest'
import { SessionPanel } from '@/components/SessionPanel'
import { TaskList } from '@/components/Tasks'
import type { Frame } from '@/contracts.gen'
import { transcript } from '@/lib/transcript'

afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

const NOW = 1_000_000
const said: Frame[] = [
  { seq: 1, at: NOW - 70, event: { type: 'tool.call', call_id: 'c1', tool: 'Agent', input: { prompt: 'Find cheap tyres.' } } },
  { seq: 2, at: NOW - 70, event: { type: 'task.started', task_id: 'a1', kind: 'agent', description: 'Compare the tyres', call_id: 'c1', agent: 'general-purpose' } },
  { seq: 3, at: NOW - 60, event: { type: 'task.started', task_id: 'b1', kind: 'command', description: 'Build the site' } },
  { seq: 4, at: NOW - 50, event: { type: 'text', text: 'Three shops found.', parent: 'c1' } },
  { seq: 5, at: NOW - 50, event: { type: 'context', used: 50_000, limit: 200_000, model: 'claude-haiku-4-5-20251001', parent: 'c1' } },
  { seq: 6, at: NOW - 40, event: { type: 'task.progress', task_id: 'a1', activity: 'Reading a shop', tokens: 50_000, tools: 3 } },
  { seq: 7, at: NOW - 20, event: { type: 'task.finished', task_id: 'b1', outcome: 'failed', summary: 'Exit code 1.' } },
]

function Panel() {
  const [opened, setOpened] = useState<string>()
  return (
    <SessionPanel session="s1" transcript={transcript(said)} web={false} opened={opened} onOpen={setOpened} onClose={vi.fn()} />
  )
}

const panel = () => {
  vi.useFakeTimers({ now: NOW * 1000 })
  render(<Panel />)
  return within(screen.getByRole('list'))
}

test('each card says what runs, on which model, for how long and how much context it has left', () => {
  const cards = panel().getAllByRole('button')
  expect(cards.map((card) => card.textContent)).toEqual([
    'Compare the tyres1m 10sHaiku 4.5 · general-purpose75%Reading a shop',
    'Build the site40sCommand in the backgroundExit code 1.',
  ])
  expect(within(cards[0]).getByRole('meter').getAttribute('aria-valuenow')).toBe('75')
})

test('a card opens what its sub-agent was asked and has said, and goes back to the panel', async () => {
  const cards = panel()
  vi.useRealTimers()
  const user = userEvent.setup()
  await user.click(cards.getAllByRole('button')[0])
  expect(screen.getByRole('heading', { name: 'Compare the tyres' })).toBeTruthy()
  expect(screen.getByText('Find cheap tyres.')).toBeTruthy()
  expect(screen.getByText('Three shops found.')).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Back to the panel' }))
  expect(screen.getByText('Sub-agents and tasks')).toBeTruthy()
})

test('the detail of a sub-agent sums up its time, context left, tokens and tools', () => {
  const cards = panel()
  act(() => cards.getAllByRole('button')[0].click())
  const facts = within(screen.getAllByRole('list')[0]).getAllByRole('listitem')
  expect(facts.slice(0, 3).map((fact) => fact.textContent)).toEqual(['1m 10s', '75%left', '50K tokens'])
  expect(within(facts[3]).getByText('Tools used: 3')).toBeTruthy()
})

test('a session of a thousand tasks draws the first of them, and more as the end of the list comes near', () => {
  let near: (seen: { isIntersecting: boolean }[]) => void = () => {}
  vi.stubGlobal(
    'IntersectionObserver',
    class {
      constructor(seen: typeof near) {
        near = seen
      }
      observe() {}
      disconnect() {}
    },
  )
  const tasks = Array.from({ length: 1000 }, (_, at) => ({
    id: `t${at}`,
    kind: 'command' as const,
    description: `Task ${at}`,
    agent: '',
    activity: '',
    tokens: 0,
    tools: 0,
    summary: '',
  }))
  render(<TaskList tasks={tasks} gauges={{}} onOpen={vi.fn()} />)
  expect(screen.getAllByText(/^Task \d+$/)).toHaveLength(30)
  act(() => near([{ isIntersecting: true }]))
  expect(screen.getAllByText(/^Task \d+$/)).toHaveLength(60)
  vi.unstubAllGlobals()
})
