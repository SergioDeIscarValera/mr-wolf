import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { Chat } from '@/components/Chat'
import type { Frame } from '@/contracts.gen'
import { api } from '@/lib/api'

afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

test('while the agent works the chat says for how long, to the second', () => {
  vi.useFakeTimers({ now: 1_000_000 })
  const socket = { close: vi.fn() } as unknown as WebSocket
  vi.spyOn(api, 'stream').mockImplementation(() => socket)
  render(<Chat session={{ id: 'a1', project: 'car', state: 'busy' }} onChange={() => undefined} onTurn={() => undefined} />)
  const frame: Frame = { seq: 1, at: 1_000_000 / 1000 - 65, event: { type: 'prompt', text: 'Wash the car.' } }
  act(() => {
    socket.onmessage?.({ data: JSON.stringify([frame]) } as MessageEvent)
    vi.advanceTimersToNextFrame()
  })
  expect(screen.getByText('1m 05s')).toBeTruthy()
  act(() => vi.advanceTimersByTime(2000))
  expect(screen.getByText('1m 07s')).toBeTruthy()
})
