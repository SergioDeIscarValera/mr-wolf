import { act, cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { Chat } from '@/components/Chat'
import type { Frame } from '@/contracts.gen'
import { api } from '@/lib/api'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})
let socket: WebSocket
beforeEach(() => {
  socket = { close: vi.fn() } as unknown as WebSocket
  vi.spyOn(api, 'stream').mockImplementation(() => socket)
})

const chat = (id = 'a1') =>
  render(<Chat session={{ id, project: 'car', state: 'idle' }} onChange={() => undefined} onTurn={() => undefined} />)

test('a person writing to an idle session wakes it once, not at every key', async () => {
  const wake = vi.spyOn(api, 'wake').mockResolvedValue(undefined)
  chat()
  await userEvent.type(screen.getByLabelText('Message'), 'Wash the car.')
  expect(wake.mock.calls).toEqual([['a1']])
})

test('nothing wakes a session at work, nor a message emptied', async () => {
  const wake = vi.spyOn(api, 'wake').mockResolvedValue(undefined)
  chat()
  const prompt: Frame = { seq: 1, at: 1, event: { type: 'prompt', text: 'Wash the car.' } }
  act(() => socket.onmessage?.({ data: JSON.stringify([prompt]) } as MessageEvent))
  await userEvent.type(screen.getByLabelText('Message'), 'And the tyres.')
  cleanup()
  chat('b2')
  await userEvent.type(screen.getByLabelText('Message'), '   ')
  expect(wake).not.toHaveBeenCalled()
})

test('a session that cannot be woken leaves the message as it is', async () => {
  vi.spyOn(api, 'wake').mockRejectedValue(new Error('down'))
  chat()
  await userEvent.type(screen.getByLabelText('Message'), 'Wash')
  expect((screen.getByLabelText('Message') as HTMLTextAreaElement).value).toBe('Wash')
  expect(screen.queryByRole('alert')).toBeNull()
})
