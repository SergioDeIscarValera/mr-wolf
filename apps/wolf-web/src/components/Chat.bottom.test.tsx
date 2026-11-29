import { act, cleanup, fireEvent, render } from '@testing-library/react'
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
})
