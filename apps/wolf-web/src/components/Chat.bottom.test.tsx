import { act, cleanup, render } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { Chat } from '@/components/Chat'
import { api } from '@/lib/api'

afterEach(cleanup)

const SESSION = { id: 'a1', project: 'car', state: 'idle' } as const

test('a reader at the end stays there when what was said grows, and one who went up is left alone', async () => {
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

  box.scrollTop = 100
  await act(async () => box.dispatchEvent(new Event('scroll', { bubbles: true })))
  await act(async () => grow())
  expect(box.scrollTop).toBe(100)
})
