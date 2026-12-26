import { act, cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { Chat } from '@/components/Chat'
import type { Frame, Options } from '@/contracts.gen'
import { api } from '@/lib/api'
import { type Listener, speak, wake } from '@/lib/speech/speak'

vi.mock('@/lib/speech/speak', () => ({ speak: vi.fn(), hush: vi.fn(), wake: vi.fn() }))
afterEach(cleanup)

const SESSION = { id: 'a1', project: 'car', state: 'idle' } as const
const OPTIONS: Options = { models: [], model: null, effort: 'high', levels: [], speech: true }

async function chat(options = OPTIONS) {
  let socket: { onmessage?: (message: { data: string }) => void } = {}
  vi.spyOn(api, 'stream').mockImplementation(() => (socket = { close: vi.fn() } as never) as unknown as WebSocket)
  vi.stubGlobal('requestAnimationFrame', (draw: () => void) => (queueMicrotask(draw), 1))
  render(<Chat session={SESSION} options={options} onChange={() => undefined} onTurn={() => undefined} />)
  let seq = 0
  return (...events: Frame['event'][]) =>
    act(async () => socket.onmessage?.({ data: JSON.stringify(events.map((event) => ({ seq: ++seq, event }))) }))
}

const DONE = { type: 'turn.finished', outcome: 'completed' } as const
const offers = () => screen.queryAllByRole('button', { name: 'Listen' })

test('only the last message offers to be heard, once the agent is done', async () => {
  const say = await chat()
  await say({ type: 'prompt', text: 'Is it clean?' }, { type: 'text', text: 'Let me look.' })
  expect(offers()).toHaveLength(0)
  await say({ type: 'text', text: 'Spotless.' }, DONE)
  expect(offers()).toHaveLength(1)
  expect(wake).not.toHaveBeenCalled()
  await userEvent.hover(offers()[0])
  expect(wake).toHaveBeenCalledOnce()
  await userEvent.click(offers()[0])
  expect(vi.mocked(speak).mock.lastCall?.[0]).toEqual(['Spotless.'])
})

test('what is being heard keeps its controls while the agent works again', async () => {
  let on: Listener
  vi.mocked(speak).mockImplementation((_pieces, _language, listener) => {
    on = listener
    return { toggle: vi.fn(), stop: vi.fn() }
  })
  const say = await chat()
  await say({ type: 'prompt', text: 'Is it clean?' }, { type: 'text', text: 'Spotless.' }, DONE)
  await userEvent.click(offers()[0])
  await say({ type: 'prompt', text: 'And the seat?' })
  expect(screen.getByRole('button', { name: 'Be quiet' })).toBeTruthy()
  act(() => on.onEnd())
  expect(screen.queryByRole('button', { name: 'Be quiet' })).toBeNull()
  expect(offers()).toHaveLength(0)
})

test('a machine with no voice offers nothing', async () => {
  const say = await chat({ ...OPTIONS, speech: false })
  await say({ type: 'prompt', text: 'Is it clean?' }, { type: 'text', text: 'Spotless.' }, DONE)
  expect(offers()).toHaveLength(0)
})
