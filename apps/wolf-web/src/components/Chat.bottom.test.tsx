import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { Chat } from '@/components/Chat'
import { api } from '@/lib/api'

afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

const SESSION = { id: 'a1', project: 'car', state: 'idle' } as const

test('a reader at the end stays there however what was said moves, and one who went up is left alone', async () => {
  vi.spyOn(api, 'stream').mockImplementation(() => ({ close: vi.fn() }) as unknown as WebSocket)
  let grow = () => {}
  vi.stubGlobal(
    'ResizeObserver',
    class {
      constructor(grown: () => void) {
        grow = grown
      }
      observe() {}
      disconnect() {}
    },
  )
  render(<Chat session={SESSION} onChange={() => undefined} onTurn={() => undefined} />)
  const box = document.querySelector('.overflow-y-auto') as HTMLElement
  Object.defineProperty(box, 'scrollHeight', { value: 900, configurable: true })
  Object.defineProperty(box, 'clientHeight', { value: 300, configurable: true })

  // A picture loads: nothing new was said, and the end is further down.
  await act(async () => grow())
  expect(box.scrollTop).toBe(900)

  // It grew again before the chat heard it had moved: short of the end, and still following.
  Object.defineProperty(box, 'scrollHeight', { value: 2000, configurable: true })
  await act(async () => box.dispatchEvent(new Event('scroll', { bubbles: true })))
  await act(async () => grow())
  expect(box.scrollTop).toBe(2000)

  // It moves up by itself, as when what was above got shorter: still following.
  box.scrollTop = 1500
  await act(async () => box.dispatchEvent(new Event('scroll', { bubbles: true })))
  await act(async () => grow())
  expect(box.scrollTop).toBe(2000)

  // The reader turns the wheel and goes up: left where they are.
  fireEvent.wheel(box, { deltaY: -400 })
  box.scrollTop = 100
  await act(async () => box.dispatchEvent(new Event('scroll', { bubbles: true })))
  await act(async () => grow())
  expect(box.scrollTop).toBe(100)

  // Back at the end, by hand: followed again.
  box.scrollTop = 1980
  Object.defineProperty(box, 'clientHeight', { value: 0, configurable: true })
  await act(async () => box.dispatchEvent(new Event('scroll', { bubbles: true })))
  Object.defineProperty(box, 'scrollHeight', { value: 2600, configurable: true })
  await act(async () => grow())
  expect(box.scrollTop).toBe(2600)

  // Later the wheel is turned down, and the browser, still easing to the end there was,
  // pulls the chat back from the end there is now: nobody went up, still following.
  vi.spyOn(performance, 'now').mockReturnValue(performance.now() + 60_000)
  await act(async () => box.dispatchEvent(new Event('scroll', { bubbles: true })))
  fireEvent.wheel(box, { deltaY: 400 })
  Object.defineProperty(box, 'scrollHeight', { value: 3400, configurable: true })
  box.scrollTop = 2500
  await act(async () => box.dispatchEvent(new Event('scroll', { bubbles: true })))
  await act(async () => grow())
  expect(box.scrollTop).toBe(3400)
})

test('a reader who went up is taken to the end by the message they send', async () => {
  const socket = { close: vi.fn() } as unknown as WebSocket
  vi.spyOn(api, 'stream').mockImplementation(() => socket)
  const sent = vi.spyOn(api, 'send').mockResolvedValue(undefined)
  render(<Chat session={SESSION} onChange={() => undefined} onTurn={() => undefined} />)
  act(() => socket.onmessage?.({ data: '[]' } as MessageEvent))
  const box = document.querySelector('.overflow-y-auto') as HTMLElement
  Object.defineProperty(box, 'scrollHeight', { value: 2000, configurable: true })
  Object.defineProperty(box, 'clientHeight', { value: 300, configurable: true })
  fireEvent.wheel(box, { deltaY: -400 })
  box.scrollTop = 100
  await act(async () => box.dispatchEvent(new Event('scroll', { bubbles: true })))

  fireEvent.change(screen.getByRole('textbox', { name: 'Message' }), { target: { value: 'Now the tyres.' } })
  await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Send' })))
  expect(sent).toHaveBeenCalled()
  expect(box.scrollTop).toBe(2000)
})

/** A chat of `count` texts, with the reader gone up from its end. */
async function wentUp(count: number) {
  const socket = { close: vi.fn() } as unknown as WebSocket
  vi.spyOn(api, 'stream').mockImplementation(() => socket)
  vi.stubGlobal('requestAnimationFrame', (draw: () => void) => (queueMicrotask(draw), 1))
  render(<Chat session={SESSION} onChange={() => undefined} onTurn={() => undefined} />)
  const say = (from: number, to: number) => {
    const frames = Array.from({ length: to - from + 1 }, (_, at) => ({
      seq: from + at,
      event: { type: 'text', text: `Step ${from + at}.` },
    }))
    return act(async () => socket.onmessage?.({ data: JSON.stringify(frames) } as MessageEvent))
  }
  await say(1, count)
  const box = document.querySelector('.overflow-y-auto') as HTMLElement
  Object.defineProperty(box, 'scrollHeight', { value: 2000, configurable: true })
  Object.defineProperty(box, 'clientHeight', { value: 300, configurable: true })
  box.scrollTop = 1700
  await act(async () => box.dispatchEvent(new Event('scroll', { bubbles: true })))
  expect(screen.queryByRole('button', { name: /^Go to the end/ })).toBeNull()
  fireEvent.wheel(box, { deltaY: -400 })
  box.scrollTop = 900
  await act(async () => box.dispatchEvent(new Event('scroll', { bubbles: true })))
  return { box, say }
}

test('away from the end a button leads back to it, and says when there is something new there', async () => {
  const { box, say } = await wentUp(70)
  expect(screen.getByRole('button', { name: 'Go to the end' })).toBeTruthy()
  expect(screen.queryByText('Step 10.')).toBeNull()

  await say(71, 75)
  // What is being read stays drawn, however much is said after it.
  expect(screen.getByText('Step 11.')).toBeTruthy()
  expect(box.scrollTop).toBe(900)

  fireEvent.click(screen.getByRole('button', { name: 'Go to the end: there is more' }))
  expect(box.scrollTop).toBe(2000)
  expect(screen.queryByRole('button', { name: /^Go to the end/ })).toBeNull()
})

test('the button to the end leaves a reader who stands still, and is back when they move', async () => {
  vi.useFakeTimers()
  const { box } = await wentUp(70)
  const button = screen.getByRole('button', { name: 'Go to the end' })
  const hidden = () => button.className.split(' ').includes('opacity-0')
  const move = (top: number) => {
    box.scrollTop = top
    fireEvent.scroll(box)
  }
  move(800)
  act(() => vi.advanceTimersByTime(1000))
  // Still going: the wait starts again with every move.
  move(700)
  act(() => vi.advanceTimersByTime(1000))
  expect(hidden()).toBe(false)
  act(() => vi.advanceTimersByTime(1000))
  expect(hidden()).toBe(true)

  // Down as well as up.
  move(750)
  expect(hidden()).toBe(false)

  // It does not go from under the pointer.
  const over = vi.spyOn(button, 'matches').mockReturnValue(true)
  act(() => vi.advanceTimersByTime(5000))
  expect(hidden()).toBe(false)
  over.mockReturnValue(false)
  act(() => vi.advanceTimersByTime(2000))
  expect(hidden()).toBe(true)
})

test('what came before is drawn as its reader gets near, and not while they are at the end', async () => {
  const watched: (() => void)[] = []
  vi.stubGlobal(
    'IntersectionObserver',
    class {
      constructor(near: (seen: { isIntersecting: boolean }[]) => void) {
        watched.push(() => near([{ isIntersecting: true }]))
      }
      observe() {}
      disconnect() {}
    },
  )
  await wentUp(130)
  expect(watched).toHaveLength(1)
  expect(screen.queryByText('Step 70.')).toBeNull()
  act(() => watched[0]())
  expect(screen.getByText('Step 11.')).toBeTruthy()
  expect(screen.queryByText('Step 10.')).toBeNull()
  act(() => watched[1]())
  expect(screen.getByText('Step 1.')).toBeTruthy()
  // All of it is there: nothing is left to watch for.
  expect(screen.queryByRole('button', { name: 'Show earlier' })).toBeNull()
  expect(watched).toHaveLength(2)
})
