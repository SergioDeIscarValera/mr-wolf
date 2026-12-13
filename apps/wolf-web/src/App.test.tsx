import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import App from '@/App'
import type { Frame } from '@/contracts.gen'
import { api } from '@/lib/api'

const SESSION = { id: 'a1', project: 'car', state: 'idle', active_at: 1 } as const
let socket: { onmessage?: (message: { data: string }) => void; close: () => void }
const receive = (...events: Frame['event'][]) =>
  events.forEach((event, index) => socket.onmessage?.({ data: JSON.stringify([{ seq: index + 1, event }]) }))
/** What a new session's stream opens with: all there was, which is nothing. */
const opened = async () => {
  await waitFor(() => expect(socket.onmessage).toBeTypeOf('function'))
  act(() => socket.onmessage?.({ data: '[]' }))
}

beforeEach(() => {
  let sessions: (typeof SESSION)[] = []
  vi.spyOn(api, 'projects').mockResolvedValue([{ name: 'car' }])
  vi.spyOn(api, 'sessions').mockImplementation(async () => sessions)
  vi.spyOn(api, 'jobs').mockResolvedValue([])
  vi.spyOn(api, 'browserStatus').mockResolvedValue({ signed_in: true })
  vi.spyOn(api, 'changes').mockImplementation(() => ({ close: vi.fn() }) as unknown as WebSocket)
  vi.spyOn(api, 'options').mockResolvedValue({
    models: [{ id: 'haiku', name: 'Haiku 5.5', efforts: ['low', 'medium'] }],
    model: 'haiku',
    effort: 'medium',
    levels: [],
  })
  vi.spyOn(api, 'usage').mockResolvedValue({ usage: null, limits: { five_hour: 0.8 }, ceilings: { five_hour: 0.8 } })
  vi.spyOn(api, 'send').mockResolvedValue()
  vi.spyOn(api, 'open').mockImplementation(async () => {
    sessions = [SESSION]
    return SESSION
  })
  vi.spyOn(api, 'stream').mockImplementation(() => {
    socket = { close: vi.fn() }
    return socket as unknown as WebSocket
  })
})

test('a session opens from a project, takes a prompt and asks before using a tool', async () => {
  const user = userEvent.setup()
  const { unmount } = render(<App />)
  // The options say what a new session starts on: wait for them.
  await waitFor(() => expect(vi.mocked(api.options).mock.results[0]?.type).toBe('return'))
  await user.click(await screen.findByRole('button', { name: 'New session in car' }))
  expect(api.open).toHaveBeenCalledWith({ project: 'car', model: 'haiku', effort: 'medium', browser: undefined })
  await opened()
  await user.type(await screen.findByLabelText('Message'), 'Clean the car.{Enter}')
  expect(api.send).toHaveBeenCalledWith('a1', { type: 'prompt', text: 'Clean the car.', media: [] })

  const request = { type: 'permission.request', request_id: 'r1', tool: 'Bash', input: { command: 'rm -rf seats' } }
  await waitFor(() => receive({ type: 'prompt', text: 'Clean the car.' }, request as Frame['event']))
  expect(await screen.findByText('rm -rf seats')).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Deny' }))
  expect(api.send).toHaveBeenLastCalledWith('a1', { type: 'permission.answer', request_id: 'r1', allow: false })
  expect(screen.queryByRole('button', { name: 'Deny' })).toBeNull()
  // Opening, the prompt and the end of loading: the lists are not fetched on every render.
  expect(vi.mocked(api.sessions).mock.calls.length).toBeLessThan(6)
  unmount()
})

test('a session closed takes what was being written to it along', async () => {
  const user = userEvent.setup()
  const { unmount } = render(<App />)
  await waitFor(() => expect(vi.mocked(api.options).mock.results[0]?.type).toBe('return'))
  await user.click(await screen.findByRole('button', { name: 'New session in car' }))
  await user.type(await screen.findByLabelText('Message'), 'Clean the car.')
  expect(localStorage.getItem('wolf.draft.a1')).toBe('Clean the car.')

  vi.spyOn(api, 'close').mockResolvedValue()
  await user.click(screen.getByRole('button', { name: 'Close New session' }))
  await user.click(await screen.findByRole('button', { name: 'Close it' }))
  await waitFor(() => expect(api.close).toHaveBeenCalledWith('a1'))
  await waitFor(() => expect(localStorage.getItem('wolf.draft.a1')).toBeNull())
  unmount()
})

test('a session of an archived project is read without bringing it back, until asked to', async () => {
  const user = userEvent.setup()
  vi.spyOn(api, 'projects').mockResolvedValue([{ name: 'car', archived: true }])
  vi.spyOn(api, 'sessions').mockResolvedValue([{ ...SESSION, title: 'Clean the car.' }])
  vi.spyOn(api, 'changeProject').mockResolvedValue({ name: 'car' })
  const { unmount } = render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Archived, 1' }))
  await user.click(screen.getByRole('button', { name: 'car' }))
  await user.click(screen.getByRole('button', { name: 'Clean the car.' }))

  expect(await screen.findByText('Archived: here to read. Bring it back to write to it.')).toBeTruthy()
  expect(screen.queryByLabelText('Message')).toBeNull()
  expect(api.changeProject).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: 'Bring back' }))
  expect(api.changeProject).toHaveBeenCalledWith('car', { archived: false })
  unmount()
})

test('the address opens its session, follows the session chosen and goes back with the browser', async () => {
  const user = userEvent.setup()
  const wax = { ...SESSION, id: 'b2', title: 'Wax it.' }
  vi.spyOn(api, 'sessions').mockResolvedValue([{ ...SESSION, title: 'Clean the car.' }, wax])
  history.replaceState(null, '', '/car/a1')
  const steps = history.length
  const { unmount } = render(<App />)
  expect(await screen.findByRole('heading', { name: 'Clean the car.' })).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Wax it.' }))
  await waitFor(() => expect(location.pathname).toBe('/car/b2'))
  expect(history.length).toBe(steps + 1)

  history.replaceState(null, '', '/car/a1')
  act(() => void dispatchEvent(new PopStateEvent('popstate')))
  expect(await screen.findByRole('heading', { name: 'Clean the car.' })).toBeTruthy()
  unmount()
})

test('a project alone in the address opens a new session of it, in place of the address', async () => {
  history.replaceState(null, '', '/car')
  const steps = history.length
  const { unmount } = render(<App />)
  await waitFor(() => expect(location.pathname).toBe('/car/a1'))
  expect(api.open).toHaveBeenCalledTimes(1)
  expect(api.open).toHaveBeenCalledWith(expect.objectContaining({ project: 'car' }))
  expect(history.length).toBe(steps)
  unmount()
})

test('an address that names nothing there leads to the start, and opens nothing', async () => {
  for (const address of ['/car/gone', '/boat', '/boat/a1']) {
    history.replaceState(null, '', address)
    const { unmount } = render(<App />)
    await waitFor(() => expect(location.pathname).toBe('/'))
    expect(screen.getByText('I solve problems.')).toBeTruthy()
    unmount()
  }
  expect(api.open).not.toHaveBeenCalled()
})

test('a failure of the engine is said, and the models arrive once it works again', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  vi.mocked(api.options).mockRejectedValueOnce(new Error('Not logged in.'))
  const { unmount } = render(<App />)
  expect((await screen.findByRole('alert')).textContent).toContain('Not logged in.')
  await vi.advanceTimersByTimeAsync(30_000)
  await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
  expect(api.options).toHaveBeenCalledTimes(2)
  unmount()
  vi.useRealTimers()
})

test('the projects and sessions are put away on a wide screen, and stay away the next time', async () => {
  const user = userEvent.setup()
  const first = render(<App />)
  const side = () => screen.getByRole('navigation', { name: 'Projects and sessions' })
  expect(side().className).not.toContain('md:hidden')
  await user.click(screen.getByRole('button', { name: 'Hide projects and sessions' }))
  expect(side().className).toContain('md:hidden')
  first.unmount()

  render(<App />)
  expect(side().className).toContain('md:hidden')
  await user.click(screen.getByRole('button', { name: 'Show projects and sessions' }))
  expect(side().className).not.toContain('md:hidden')
})
