import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { Chat } from '@/components/Chat'
import { api } from '@/lib/api'

afterEach(cleanup)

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
