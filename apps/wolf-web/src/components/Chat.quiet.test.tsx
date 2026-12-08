import { act, cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { Chat } from '@/components/Chat'
import type { Frame } from '@/contracts.gen'
import { api } from '@/lib/api'

beforeEach(() => localStorage.clear())
afterEach(cleanup)

const SESSION = { id: 'a1', project: 'car', state: 'idle' } as const
const EVENTS: Frame['event'][] = [
  { type: 'prompt', text: 'Is it clean?' },
  { type: 'tool.call', call_id: 'c1', tool: 'Bash', input: { command: 'ls trunk' } },
  { type: 'text', text: 'Spotless.' },
]

async function chat() {
  let socket: { onmessage?: (message: { data: string }) => void } = {}
  vi.spyOn(api, 'stream').mockImplementation(() => (socket = { close: vi.fn() } as never) as unknown as WebSocket)
  vi.stubGlobal('requestAnimationFrame', (draw: () => void) => (queueMicrotask(draw), 1))
  render(<Chat session={SESSION} onChange={() => undefined} onTurn={() => undefined} />)
  for (const [index, event] of EVENTS.entries())
    await act(async () => socket.onmessage?.({ data: JSON.stringify([{ seq: index + 1, event }]) }))
}

test('the tools the agent uses are put away with one button, and stay away the next time', async () => {
  await chat()
  expect(screen.getByText('ls trunk')).toBeTruthy()

  await userEvent.click(screen.getByRole('button', { name: 'Show the tools the agent uses' }))
  expect(screen.queryByText('ls trunk')).toBeNull()
  expect(screen.getByText('Is it clean?')).toBeTruthy()
  expect(screen.getByText('Spotless.')).toBeTruthy()

  cleanup()
  await chat()
  expect(screen.queryByText('ls trunk')).toBeNull()
  expect(screen.getByRole('button', { name: 'Show the tools the agent uses' }).getAttribute('aria-pressed')).toBe('false')
})
