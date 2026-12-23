import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { BrowserView } from '@/components/BrowserView'
import type { BrowserState } from '@/contracts.gen'
import { api } from '@/lib/api'
import * as clipboard from '@/lib/clipboard'

type Socket = {
  readyState: number
  send: ReturnType<typeof vi.fn>
  close: ReturnType<typeof vi.fn>
  onopen?: () => void
  onmessage?: (message: { data: string | Blob }) => void
  onclose?: (event: { code: number; reason?: string }) => void
}
let socket: Socket
const STATE: BrowserState = {
  tabs: [{ id: 't1', title: 'Wolf', url: 'https://example.com/' }],
  tab: 't1',
  control: true,
}
const all = () => socket.send.mock.calls.map(([message]) => JSON.parse(message as string) as { type: string })
/** What the person did: all that was sent but the word that a picture was drawn. */
const sent = () => all().filter(({ type }) => type !== 'seen')
const drawn = vi.fn()
const tell = (state: Partial<BrowserState> = {}) =>
  act(() => socket.onmessage?.({ data: JSON.stringify({ ...STATE, ...state }) }))
const picture = () => act(async () => socket.onmessage?.({ data: new Blob(['jpeg']) }))

beforeEach(() => {
  // A browser without a screen draws nothing: what would be drawn is written down instead.
  drawn.mockClear()
  vi.stubGlobal('createImageBitmap', async () => ({ width: 1000, height: 500, close: vi.fn() }))
  HTMLCanvasElement.prototype.getContext = (() => ({ drawImage: drawn })) as never
  vi.spyOn(api, 'browser').mockImplementation(() => {
    socket = { readyState: WebSocket.OPEN, send: vi.fn(), close: vi.fn() }
    return socket as unknown as WebSocket
  })
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  vi.useRealTimers()
})

test('it shows the tab of the server and only watches until the person takes control', async () => {
  render(<BrowserView />)
  expect(screen.getByText('Opening the browser…')).toBeTruthy()
  tell()
  await picture()
  const page = screen.getByRole('img', { name: 'Wolf' }) as HTMLCanvasElement
  // Drawn at its own size, in a room it fills without changing shape, and said to be drawn.
  expect([page.width, page.height, drawn.mock.calls.length]).toEqual([1000, 500, 1])
  expect(page.style.aspectRatio).toBe('2 / 1')
  expect(all()).toEqual([{ type: 'seen' }])
  expect((screen.getByLabelText('Address') as HTMLInputElement).value).toBe('https://example.com/')

  // Watching: a press on the picture does nothing.
  fireEvent.pointerDown(page, { clientX: 10, clientY: 10 })
  expect(sent()).toEqual([])
  await userEvent.click(screen.getByRole('button', { name: 'Take control' }))
  expect(screen.getByText('It is yours: click on the page and type.')).toBeTruthy()
})

test('with control, what is done on the picture is sent as done on the page', async () => {
  render(<BrowserView />)
  tell()
  await picture()
  await userEvent.click(screen.getByRole('button', { name: 'Take control' }))
  const page = screen.getByRole('img', { name: 'Wolf' })
  page.getBoundingClientRect = () => ({ left: 0, top: 0, width: 200, height: 100 }) as DOMRect

  fireEvent.pointerDown(page, { clientX: 100, clientY: 25, button: 0, detail: 1 })
  fireEvent.keyDown(page.parentElement!, { key: 'a', code: 'KeyA', keyCode: 65 })
  fireEvent.keyDown(page.parentElement!, { key: 'Enter', code: 'Enter', keyCode: 13, shiftKey: true })
  expect(sent()).toEqual([
    { type: 'pointer', kind: 'down', x: 0.5, y: 0.25, button: 'left', clicks: 1 },
    { type: 'key', kind: 'down', key: 'a', code: 'KeyA', key_code: 65, text: 'a', modifiers: 0 },
    { type: 'key', kind: 'down', key: 'Enter', code: 'Enter', key_code: 13, text: '\r', modifiers: 8 },
  ])

  socket.send.mockClear()
  await userEvent.clear(screen.getByLabelText('Address'))
  await userEvent.type(screen.getByLabelText('Address'), 'example.org{Enter}')
  await userEvent.click(screen.getByRole('button', { name: 'Reload' }))
  expect(sent()).toEqual([
    { type: 'go', to: 'address', url: 'example.org' },
    { type: 'go', to: 'reload' },
  ])
})

test('while the agent works on it the person can only watch, and gets it back when it is free', async () => {
  render(<BrowserView />)
  tell()
  await picture()
  await userEvent.click(screen.getByRole('button', { name: 'Take control' }))
  tell({ control: false })
  expect(screen.getByText(/^The agent is working on it/)).toBeTruthy()
  fireEvent.pointerDown(screen.getByRole('img', { name: 'Wolf' }), { clientX: 1, clientY: 1 })
  expect(sent()).toEqual([])
  expect((screen.getByRole('button', { name: 'Take control' }) as HTMLButtonElement).disabled).toBe(true)

  // It had asked for the hand: free again, the hand is theirs without asking twice.
  tell()
  expect(screen.getByRole('button', { name: 'Just watch' })).toBeTruthy()
})

test('a server that opens no browser says so and is not asked again', () => {
  render(<BrowserView />)
  act(() => socket.onclose?.({ code: 4404 }))
  expect(screen.getByText('This server opens no browser of its own.')).toBeTruthy()
  expect(api.browser).toHaveBeenCalledTimes(1)
})

test('a browser that could not be opened says why, and is asked again when the person says so', async () => {
  render(<BrowserView />)
  act(() => socket.onclose?.({ code: 4404, reason: 'browser_busy' }))
  expect(screen.getByText(/open in a window of the server/)).toBeTruthy()
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(api.browser).toHaveBeenCalledTimes(2)
  act(() => socket.onclose?.({ code: 4404, reason: 'browser_failed' }))
  expect(screen.getByText('The browser of the server did not start.')).toBeTruthy()
})

test('with no tab open it says how to open one, and an address written opens it', async () => {
  render(<BrowserView />)
  tell({ tabs: [], tab: '' })
  expect(screen.getByText('No tab is open. Take control to go somewhere.')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Close this tab' })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Take control' }))
  await userEvent.type(screen.getByLabelText('Address'), 'oil.example{Enter}')
  expect(sent()).toEqual([{ type: 'go', to: 'address', url: 'oil.example' }])
})

test('tabs are closed from the view, this one or all the others, once the person has control', async () => {
  render(<BrowserView />)
  const tabs = [...STATE.tabs, { id: 't2', title: 'Oil', url: 'https://oil.example/' }, { id: 't3', title: '', url: 'about:blank' }]
  tell({ tabs })
  expect((screen.getByRole('button', { name: 'Close this tab' }) as HTMLButtonElement).disabled).toBe(true)
  await userEvent.click(screen.getByRole('button', { name: 'Take control' }))
  await userEvent.click(screen.getByRole('button', { name: 'Close the other tabs' }))
  await userEvent.click(screen.getByRole('button', { name: 'Close this tab' }))
  expect(sent()).toEqual([
    { type: 'close', id: 't2' },
    { type: 'close', id: 't3' },
    { type: 'close', id: 't1' },
  ])
})

test('asked to sign in, it waits for the agent to let go, then takes the hand and opens the sign in', () => {
  const signing = vi.fn()
  const { rerender } = render(<BrowserView signIn onSigningIn={signing} />)
  tell({ control: false })
  expect([sent(), signing.mock.calls.length]).toEqual([[], 0])
  tell()
  expect([sent(), signing.mock.calls.length]).toEqual([[{ type: 'sign_in' }], 1])
  expect(screen.getByRole('button', { name: 'Just watch' })).toBeTruthy()
  rerender(<BrowserView signingIn onSigningIn={signing} />)
  expect(screen.getByText(/Open for you to sign in/)).toBeTruthy()
})

test('it says how much room the picture has, and asks for the page to fit it once it is in hand', async () => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(700)
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(400)
  render(<BrowserView />)
  act(() => socket.onopen?.())
  const room = { type: 'room', width: 700, height: 400, density: 1 }
  expect(sent().at(-1)).toEqual({ ...room, fit: false })
  tell()
  await userEvent.click(screen.getByRole('button', { name: 'Take control' }))
  expect(sent().at(-1)).toEqual({ ...room, fit: true })
  // Not wanted so, it is not asked for again: this browser remembers.
  await userEvent.click(screen.getByRole('button', { name: 'Fit the page to this view' }))
  expect(sent().at(-1)).toEqual({ ...room, fit: false })
  cleanup()
  render(<BrowserView />)
  tell()
  await userEvent.click(screen.getByRole('button', { name: 'Take control' }))
  expect(sent().at(-1)).toEqual({ ...room, fit: false })
})

test('with nobody looking nothing is asked for, and a view the server let go comes back when they do', () => {
  vi.useFakeTimers()
  const hidden = vi.spyOn(document, 'hidden', 'get')
  const turn = (away: boolean) => {
    hidden.mockReturnValue(away)
    act(() => void document.dispatchEvent(new Event('visibilitychange')))
  }
  render(<BrowserView />)
  tell()
  turn(true)
  turn(false)
  expect(sent()).toEqual([{ type: 'look', on: false }, { type: 'look', on: true }])

  turn(true)
  act(() => socket.onclose?.({ code: 4408 }))
  act(() => void vi.advanceTimersByTime(60_000))
  expect(api.browser).toHaveBeenCalledTimes(1)
  turn(false)
  expect(api.browser).toHaveBeenCalledTimes(2)
})

test('a shortcut edits the page with Command as with Control, and what is copied comes to this clipboard', async () => {
  const copied = vi.spyOn(clipboard, 'copy').mockResolvedValue(true)
  render(<BrowserView />)
  tell()
  await picture()
  await userEvent.click(screen.getByRole('button', { name: 'Take control' }))
  const room = screen.getByRole('img', { name: 'Wolf' }).parentElement!
  fireEvent.keyDown(room, { key: 'a', code: 'KeyA', keyCode: 65, metaKey: true })
  fireEvent.keyDown(room, { key: 'Z', code: 'KeyZ', keyCode: 90, ctrlKey: true, shiftKey: true })
  fireEvent.keyDown(room, { key: 'c', code: 'KeyC', keyCode: 67, ctrlKey: true })
  fireEvent.keyUp(room, { key: 'c', code: 'KeyC', keyCode: 67, ctrlKey: true })
  expect(sent().map((key) => (key as { commands?: string[] }).commands)).toEqual([['selectAll'], ['redo'], ['copy'], undefined])

  act(() => socket.onmessage?.({ data: JSON.stringify({ type: 'clipboard', text: 'The Bonnie situation' }) }))
  expect(copied).toHaveBeenCalledWith('The Bonnie situation')
  expect(screen.getByRole('img', { name: 'Wolf' })).toBeTruthy()

  socket.send.mockClear()
  await userEvent.click(screen.getByRole('button', { name: 'Copy what is selected' }))
  expect(sent()).toEqual([
    { type: 'key', kind: 'down', key: 'c', code: 'KeyC', key_code: 67, modifiers: 2, commands: ['copy'] },
    { type: 'key', kind: 'up', key: 'c', code: 'KeyC', key_code: 67, modifiers: 2 },
  ])
})
