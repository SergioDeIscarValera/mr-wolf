import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { Chat } from '@/components/Chat'
import type { Frame } from '@/contracts.gen'
import { api } from '@/lib/api'

afterEach(cleanup)

const SESSION = { id: 'a1', project: 'car', state: 'idle' } as const

test('the browser comes up when the agent goes to the web, and its way in leaves with the next prompt', async () => {
  let socket: { onmessage?: (message: { data: string }) => void } = {}
  vi.spyOn(api, 'stream').mockImplementation(() => (socket = { close: vi.fn() } as never) as unknown as WebSocket)
  vi.stubGlobal('requestAnimationFrame', (draw: () => void) => (queueMicrotask(draw), 1))
  vi.stubGlobal('matchMedia', () => ({ matches: true }))
  const onWatch = vi.fn()
  render(<Chat session={SESSION} onChange={() => undefined} onTurn={() => undefined} onWatch={onWatch} />)
  let seq = 0
  const receive = (event: Frame['event']) =>
    act(async () => socket.onmessage?.({ data: JSON.stringify({ seq: ++seq, event }) }))

  await receive({ type: 'prompt', text: 'Book the table.' })
  await receive({ type: 'tool.call', call_id: 'c1', tool: 'Bash', input: { command: 'ls' } })
  expect(screen.queryByRole('button', { name: 'Watch the browser' })).toBeNull()
  expect(onWatch).not.toHaveBeenCalled()

  await receive({ type: 'tool.call', call_id: 'c2', tool: 'mcp__claude-in-chrome__navigate', input: {} })
  await receive({ type: 'tool.call', call_id: 'c3', tool: 'mcp__claude-in-chrome__find', input: {} })
  expect(screen.getByRole('button', { name: 'Watch the browser' })).toBeTruthy()
  expect(onWatch).toHaveBeenCalledTimes(1)

  await receive({ type: 'turn.finished', outcome: 'completed' })
  expect(screen.getByRole('button', { name: 'Watch the browser' })).toBeTruthy()
  await receive({ type: 'prompt', text: 'Thanks.' })
  expect(screen.queryByRole('button', { name: 'Watch the browser' })).toBeNull()
})
