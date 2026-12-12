import { act, cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { Chat } from '@/components/Chat'
import { api } from '@/lib/api'

afterEach(cleanup)

const SESSION = { id: 'a1', project: 'car', state: 'idle' } as const

test('the panel of a session is out of the way until asked for, and holds the way to its browser', async () => {
  let socket: { onmessage?: (message: { data: string }) => void } = {}
  vi.spyOn(api, 'stream').mockImplementation(() => (socket = { close: vi.fn() } as never) as unknown as WebSocket)
  vi.stubGlobal('requestAnimationFrame', (draw: () => void) => (queueMicrotask(draw), 1))
  const onWatch = vi.fn()
  const chat = (watch?: () => void) => (
    <Chat session={SESSION} onChange={() => undefined} onTurn={() => undefined} onWatch={watch} />
  )
  const { rerender } = render(chat(onWatch))
  expect(screen.queryByRole('complementary', { name: 'This session' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Watch the browser' })).toBeNull()

  await userEvent.click(screen.getByRole('button', { name: 'Show the panel of this session' }))
  expect(screen.getByText(/What the agent sees on the web/)).toBeTruthy()
  await act(async () =>
    socket.onmessage?.({
      data: JSON.stringify([{ seq: 1, event: { type: 'tool.call', call_id: 'c1', tool: 'mcp__claude-in-chrome__navigate', input: {} } }]),
    }),
  )
  expect(screen.getByText('The agent is on the web now.')).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: 'Watch the browser' }))
  expect(onWatch).toHaveBeenCalledTimes(1)
  // The browser takes the room of the panel.
  expect(screen.queryByRole('complementary', { name: 'This session' })).toBeNull()

  rerender(chat())
  await userEvent.click(screen.getByRole('button', { name: 'Show the panel of this session' }))
  expect(screen.getByText('This session does not use the browser of the server.')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Watch the browser' })).toBeNull()
})

test('a browser signed out of Claude is said above the message, with the way to sign it in', async () => {
  vi.spyOn(api, 'stream').mockImplementation(() => ({ close: vi.fn() }) as unknown as WebSocket)
  const onSignIn = vi.fn()
  const chat = (signIn?: () => void) => (
    <Chat session={SESSION} onChange={() => undefined} onTurn={() => undefined} onSignIn={signIn} />
  )
  const { rerender } = render(chat(onSignIn))
  expect(screen.getByRole('alert').textContent).toContain('signed out of Claude')
  await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
  expect(onSignIn).toHaveBeenCalledTimes(1)

  rerender(chat())
  expect(screen.queryByRole('alert')).toBeNull()
})
