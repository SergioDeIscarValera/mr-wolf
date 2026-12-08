import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { Chat } from '@/components/Chat'
import type { Frame } from '@/contracts.gen'
import { api } from '@/lib/api'

const parsed = vi.hoisted(() => ({ count: 0 }))
// Parsing Markdown is the costly part of a transcript: count how often it happens.
vi.mock('react-markdown', () => ({
  default: ({ children }: { children: string }) => {
    parsed.count += 1
    return <p>{children}</p>
  },
}))

afterEach(cleanup)

const SESSION = { id: 'a1', project: 'car', state: 'idle' } as const

/** A session as a long job leaves it: text, and tools with long output. */
const event = (index: number): Frame['event'] => {
  const call_id = `c${Math.floor(index / 3)}`
  if (index % 3 === 0) return { type: 'text', text: `Step ${index}.` }
  if (index % 3 === 1) return { type: 'tool.call', call_id, tool: 'Bash', input: { command: 'ls' } }
  return { type: 'tool.result', call_id, output: 'a line of output\n'.repeat(400), is_error: false }
}

async function receive(count: number) {
  let socket: { onmessage?: (message: { data: string }) => void } = {}
  vi.spyOn(api, 'stream').mockImplementation(() => {
    socket = { close: vi.fn() } as never
    return socket as unknown as WebSocket
  })
  // Draw at once: one frame, one draw, the worst a live session can ask for.
  vi.stubGlobal('requestAnimationFrame', (draw: () => void) => (queueMicrotask(draw), 1))
  render(<Chat session={SESSION} onChange={() => undefined} onTurn={() => undefined} />)
  for (let index = 0; index < count; index++)
    await act(async () => socket.onmessage?.({ data: JSON.stringify([{ seq: index + 1, event: event(index) }]) }))
}

test('a text is parsed once, however many frames arrive after it', async () => {
  parsed.count = 0
  await receive(90)
  expect(parsed.count).toBe(30)
})

test('a long session is drawn from its end, and the output of a closed tool not at all', async () => {
  await receive(600)
  expect(screen.getByRole('button', { name: 'Show earlier' })).toBeTruthy()
  expect(screen.queryByText('Step 0.')).toBeNull()
  expect(screen.getByText('Step 597.')).toBeTruthy()
  expect(document.querySelectorAll('details')).toHaveLength(75)
  expect(document.querySelectorAll('pre')).toHaveLength(0)
})
