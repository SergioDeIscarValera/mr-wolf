import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { Chat } from '@/components/Chat'
import type { Frame } from '@/contracts.gen'
import { api } from '@/lib/api'

afterEach(cleanup)

const said: Frame[] = [
  { seq: 1, event: { type: 'tool.call', call_id: 'c1', tool: 'Agent', input: { prompt: 'Find cheap tyres.' } } },
  { seq: 2, event: { type: 'task.started', task_id: 'a1', kind: 'agent', description: 'Compare the tyres', call_id: 'c1', agent: 'general-purpose' } },
  { seq: 3, event: { type: 'tool.result', call_id: 'c1', output: 'Async agent launched successfully.' } },
  { seq: 4, event: { type: 'text', text: 'Three shops found.', parent: 'c1' } },
]

function chat(frames: Frame[]) {
  const socket = { close: vi.fn() } as unknown as WebSocket
  vi.spyOn(api, 'stream').mockImplementation(() => socket)
  render(<Chat session={{ id: 's1', project: 'car', state: 'idle' }} onChange={() => undefined} onTurn={() => undefined} />)
  const say = (more: Frame[]) =>
    act(() => {
      for (const frame of more) socket.onmessage?.({ data: JSON.stringify([frame]) } as MessageEvent)
    })
  say(frames)
  return say
}

test('the call that set a sub-agent going works as long as the sub-agent does, not as its tool', async () => {
  const say = chat(said)
  const call = await screen.findByRole('button', { name: /Compare the tyres/ })
  expect(call.querySelector('[role=status]')).toBeTruthy()
  say([{ seq: 5, event: { type: 'task.finished', task_id: 'a1', outcome: 'completed', summary: '' } }])
  await waitFor(() => expect(call.querySelector('[role=status]')).toBeNull())
})

test('the call that set a sub-agent going opens what it does beside the chat', async () => {
  chat(said)
  const call = await screen.findByRole('button', { name: /Compare the tyres/ })
  act(() => call.click())
  expect(await screen.findByRole('heading', { name: 'Compare the tyres' })).toBeTruthy()
  expect(screen.getByText('Three shops found.')).toBeTruthy()
})
