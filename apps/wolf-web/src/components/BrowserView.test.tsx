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

  const at = { clientX: 100, clientY: 25, button: 0 }
  fireEvent.pointerDown(page, { ...at, ctrlKey: true })
  // The press took the keys to where they are written.
  const field = screen.getByLabelText('Write into the page')
  expect(document.activeElement).toBe(field)
  fireEvent.keyDown(field, { key: 'a', code: 'KeyA', keyCode: 65 })
  fireEvent.keyDown(field, { key: 'Enter', code: 'Enter', keyCode: 13, shiftKey: true })
  expect(sent().filter(({ type }) => type !== 'room')).toEqual([
    { type: 'pointer', kind: 'down', x: 0.5, y: 0.25, button: 'left', clicks: 1, modifiers: 2 },
    { type: 'key', kind: 'down', key: 'a', code: 'KeyA', key_code: 65, text: 'a', modifiers: 0 },
    { type: 'key', kind: 'down', key: 'Enter', code: 'Enter', key_code: 13, text: '\r', modifiers: 8 },
  ])
  for (const [key, code] of [['a', 'KeyA'], ['Enter', 'Enter']]) fireEvent.keyUp(field, { key, code })

  socket.send.mockClear()
  await userEvent.clear(screen.getByLabelText('Address'))
  await userEvent.type(screen.getByLabelText('Address'), 'example.org{Enter}')
  await userEvent.click(screen.getByRole('button', { name: 'Reload' }))
  expect(sent()).toEqual([
    { type: 'go', to: 'address', url: 'example.org' },
    { type: 'go', to: 'reload' },
  ])
})

test('a move says what is held, goes once a frame and never after what came later', async () => {
  const frames: FrameRequestCallback[] = []
  vi.stubGlobal('requestAnimationFrame', (draw: FrameRequestCallback) => frames.push(draw))
  render(<BrowserView />)
  tell()
  await picture()
  await userEvent.click(screen.getByRole('button', { name: 'Take control' }))
  const page = screen.getByRole('img', { name: 'Wolf' })
  page.getBoundingClientRect = () => ({ left: 0, top: 0, width: 100, height: 100 }) as DOMRect

  // Two presses in the same place are a double one, whatever a pointer event says of itself.
  for (const kind of ['pointerDown', 'pointerUp', 'pointerDown'] as const) fireEvent[kind](page, { clientX: 10, clientY: 10, button: 0 })
  expect(sent().map((press) => (press as { clicks?: number }).clicks)).toEqual([1, 1, 2])

  socket.send.mockClear()
  for (const x of [20, 30, 40]) fireEvent.pointerMove(page, { clientX: x, clientY: 10, buttons: 1 })
  expect([sent(), frames.length]).toEqual([[], 1])
  // Let go before the frame came: the page is told where it was dragged to first, and off the picture too.
  fireEvent.pointerUp(page, { clientX: 400, clientY: 10, button: 0 })
  expect(sent()).toEqual([
    { type: 'pointer', kind: 'move', x: 0.4, y: 0.1, button: 'left', modifiers: 0 },
    { type: 'pointer', kind: 'up', x: 1, y: 0.1, button: 'left', clicks: 2, modifiers: 0 },
  ])

  socket.send.mockClear()
  for (const deltaY of [1, 2]) fireEvent.wheel(page, { clientX: 10, clientY: 10, deltaY, deltaMode: 1 })
  act(() => frames.at(-1)!(0))
  // Lines, as some browsers count them, are not pixels.
  expect(sent()).toEqual([{ type: 'wheel', x: 0.1, y: 0.1, dx: 0, dy: 120 }])
})

test('a finger presses with a tap, scrolls with a drag and holds what it stays on', async () => {
  render(<BrowserView />)
  tell()
  await picture()
  await userEvent.click(screen.getByRole('button', { name: 'Take control' }))
  const page = screen.getByRole('img', { name: 'Wolf' })
  page.getBoundingClientRect = () => ({ left: 0, top: 0, width: 500, height: 250 }) as DOMRect
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'requestAnimationFrame', 'cancelAnimationFrame', 'performance'] })
  const touch = (kind: 'pointerDown' | 'pointerMove' | 'pointerUp', x: number, y: number) =>
    fireEvent[kind](page, { clientX: x, clientY: y, pointerType: 'touch', pointerId: 1, button: 0 })
  const kinds = () => sent().map((done) => (done as { kind?: string }).kind ?? done.type)

  touch('pointerDown', 50, 50)
  expect(sent()).toEqual([])
  touch('pointerUp', 51, 50)
  expect(kinds()).toEqual(['move', 'down', 'up'])

  socket.send.mockClear()
  touch('pointerDown', 50, 100)
  touch('pointerMove', 50, 60)
  touch('pointerUp', 50, 60)
  // The picture is half as wide as the page: the page goes with the finger all the same.
  expect(sent()).toMatchObject([{ type: 'wheel', dx: 0, dy: 80 }])

  socket.send.mockClear()
  touch('pointerDown', 50, 100)
  act(() => void vi.advanceTimersByTime(500))
  touch('pointerMove', 90, 100)
  touch('pointerUp', 90, 100)
  expect(kinds()).toEqual(['down', 'move', 'up'])
})

test('a key is let go of on the page only when it was pressed there, and when the person leaves with it', async () => {
  render(<BrowserView />)
  tell()
  await picture()
  await userEvent.click(screen.getByRole('button', { name: 'Take control' }))
  fireEvent.pointerDown(screen.getByRole('img', { name: 'Wolf' }), { button: 0 })
  const field = screen.getByLabelText('Write into the page')
  socket.send.mockClear()
  // The Enter that sent an address comes up here.
  fireEvent.keyUp(field, { key: 'Enter', code: 'Enter', keyCode: 13 })
  expect(sent()).toEqual([])
  fireEvent.keyDown(field, { key: 'w', code: 'KeyW', keyCode: 87 })
  fireEvent.blur(field)
  fireEvent.keyUp(field, { key: 'w', code: 'KeyW', keyCode: 87 })
  expect(sent()).toMatchObject([
    { kind: 'down', key: 'w' },
    { kind: 'up', key: 'w' },
  ])
})

test('what a keyboard writes without a key for it reaches the page: AltGr, an accent, the one of a phone', async () => {
  render(<BrowserView />)
  tell()
  await picture()
  await userEvent.click(screen.getByRole('button', { name: 'Take control' }))
  fireEvent.pointerDown(screen.getByRole('img', { name: 'Wolf' }), { button: 0 })
  const field = screen.getByLabelText('Write into the page') as HTMLTextAreaElement
  socket.send.mockClear()
  // On Windows AltGr is Control and Alt at once: it writes, and is no shortcut of the page.
  fireEvent.keyDown(field, { key: '@', code: 'Digit2', keyCode: 50, ctrlKey: true, altKey: true, modifierAltGraph: true })
  expect(sent()).toMatchObject([{ type: 'key', key: '@', text: '@', modifiers: 0 }])

  socket.send.mockClear()
  const write = (value: string) => fireEvent.input(field, { target: { value } })
  fireEvent.keyDown(field, { key: 'Dead', keyCode: 229 })
  write(`${field.value}á`)
  write(`${field.value}Bonnie`)
  write(field.value.slice(0, -1))
  expect(sent()).toMatchObject([
    { type: 'text', text: 'á' },
    { type: 'text', text: 'Bonnie' },
    { type: 'key', kind: 'down', key: 'Backspace' },
    { type: 'key', kind: 'up', key: 'Backspace' },
  ])
})

test('what a page asks stands over its picture until it is answered, by whoever watches', async () => {
  render(<BrowserView />)
  tell({ control: false, dialog: { kind: 'prompt', message: 'Who solves problems?', text: 'Wolf' } })
  const asked = screen.getByRole('alertdialog', { name: 'The page says' })
  expect(asked.textContent).toContain('Who solves problems?')
  const answer = screen.getByLabelText('Who solves problems?')
  expect(document.activeElement).toBe(answer)
  // What it comes with is written over, as in any browser.
  await userEvent.keyboard('Wolfe{Enter}')
  expect(sent()).toEqual([{ type: 'answer', accept: true, text: 'Wolfe' }])

  tell({ dialog: { kind: 'beforeunload' } })
  expect(screen.getByRole('alertdialog', { name: 'Leave this page?' })).toBeTruthy()
  socket.send.mockClear()
  await userEvent.click(screen.getByRole('button', { name: 'Stay' }))
  // Once: it is no way of saying yes too.
  expect(sent()).toEqual([{ type: 'answer', accept: false, text: '' }])

  // A page that only says something has nothing to refuse.
  tell({ dialog: { kind: 'alert', message: 'Solved.' } })
  expect(screen.queryByRole('button', { name: 'Cancel' })).toBeNull()
  tell()
  expect(screen.queryByRole('alertdialog')).toBeNull()
})

test('a list pressed on the page opens where it is, and what is picked is sent by its place', async () => {
  render(<BrowserView />)
  tell()
  await picture()
  await userEvent.click(screen.getByRole('button', { name: 'Take control' }))
  const offered = {
    type: 'list',
    options: [{ label: 'Black' }, { label: 'Cream', group: 'Lots of' }, { label: 'Sugar', group: 'Lots of' }, { label: 'None', disabled: true }],
    chosen: 0,
    ...{ x: 0.1, y: 0.2, width: 0.3, height: 0.05 },
  }
  const list = () => act(() => socket.onmessage?.({ data: JSON.stringify(offered) }))
  list()
  const trigger = screen.getByLabelText('List of the page')
  expect([trigger.style.left, trigger.style.top, trigger.style.width]).toEqual(['10%', '20%', '30%'])
  expect(screen.getAllByRole('option').map((option) => option.dataset.state === 'checked')).toEqual([true, false, false, false])
  expect(screen.getAllByText('Lots of')).toHaveLength(1)
  await userEvent.click(screen.getByRole('option', { name: 'Sugar' }))
  expect(sent()).toEqual([{ type: 'pick', option: 2 }])
  expect(screen.queryByRole('option')).toBeNull()
  // The keys are the page's again.
  await vi.waitFor(() => expect(document.activeElement).toBe(screen.getByLabelText('Write into the page')))

  // Left as it was, nothing is said to the page.
  list()
  await userEvent.keyboard('{Escape}')
  expect([sent().length, screen.queryByRole('option')]).toEqual([1, null])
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
  expect(screen.queryByRole('tab')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Take control' }))
  await userEvent.type(screen.getByLabelText('Address'), 'oil.example{Enter}')
  expect(sent()).toEqual([{ type: 'go', to: 'address', url: 'oil.example' }])
})

test('tabs are looked at by anyone, and opened and closed once the person has control', async () => {
  render(<BrowserView />)
  const tabs = [...STATE.tabs, { id: 't2', title: 'Oil', url: 'https://oil.example/' }, { id: 't3', title: '', url: 'about:blank' }]
  tell({ tabs })
  expect(screen.getAllByRole('tab').map((tab) => [tab.textContent, tab.ariaSelected])).toEqual([
    ['Wolf', 'true'],
    ['Oil', 'false'],
    ['Empty tab', 'false'],
  ])
  await userEvent.click(screen.getByRole('tab', { name: 'Oil' }))
  expect(sent()).toEqual([{ type: 'tab', id: 't2' }])
  expect((screen.getByRole('button', { name: 'Close Wolf' }) as HTMLButtonElement).disabled).toBe(true)
  expect((screen.getByRole('button', { name: 'New tab' }) as HTMLButtonElement).disabled).toBe(true)

  await userEvent.click(screen.getByRole('button', { name: 'Take control' }))
  await userEvent.click(screen.getByRole('button', { name: 'New tab' }))
  // Open to go somewhere: that is what is written next.
  expect(document.activeElement).toBe(screen.getByLabelText('Address'))
  expect(sent().at(-1)).toEqual({ type: 'open' })
  socket.send.mockClear()
  await userEvent.click(screen.getByRole('button', { name: 'Close the other tabs' }))
  await userEvent.click(screen.getByRole('button', { name: 'Close Wolf' }))
  expect(sent()).toEqual([
    { type: 'close', id: 't2' },
    { type: 'close', id: 't3' },
    { type: 'close', id: 't1' },
  ])
})

test('a page that loads is stopped where one at rest is loaded again', async () => {
  render(<BrowserView />)
  tell()
  await userEvent.click(screen.getByRole('button', { name: 'Take control' }))
  await userEvent.click(screen.getByRole('button', { name: 'Reload' }))
  tell({ tabs: [{ ...STATE.tabs[0], loading: true }] })
  await userEvent.click(screen.getByRole('button', { name: 'Stop loading' }))
  expect(sent()).toEqual([
    { type: 'go', to: 'reload' },
    { type: 'go', to: 'stop' },
  ])
})

test('the pointer takes the shape the page gives it, while it is the hand of the person', async () => {
  render(<BrowserView />)
  tell()
  await picture()
  const page = screen.getByRole('img', { name: 'Wolf' })
  act(() => socket.onmessage?.({ data: JSON.stringify({ type: 'cursor', shape: 'pointer' }) }))
  expect(page.style.cursor).toBe('')
  await userEvent.click(screen.getByRole('button', { name: 'Take control' }))
  expect(page.style.cursor).toBe('pointer')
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
  const room = screen.getByLabelText('Write into the page')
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
