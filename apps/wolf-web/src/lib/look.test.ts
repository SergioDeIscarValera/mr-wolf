import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { watchLook } from '@/lib/look'

let hidden = false
const hide = (next: boolean) => {
  hidden = next
  document.dispatchEvent(new Event('visibilitychange'))
}
let stop = () => {}

beforeEach(() => {
  vi.useFakeTimers()
  hidden = false
  vi.spyOn(document, 'hidden', 'get').mockImplementation(() => hidden)
})
afterEach(() => {
  stop()
  vi.useRealTimers()
})

test('a page is looked at while it is in sight and somebody gives a sign of being there', () => {
  const tell = vi.fn()
  stop = watchLook(tell)
  vi.advanceTimersByTime(50_000)
  window.dispatchEvent(new Event('pointermove'))
  vi.advanceTimersByTime(50_000)
  expect(tell.mock.calls).toEqual([[{ type: 'look', on: true, idle: 0 }]])
  // A minute with no sign of anybody, which is said with it.
  vi.advanceTimersByTime(10_000)
  expect(tell).toHaveBeenLastCalledWith({ type: 'look', on: false, idle: 60 })
  window.dispatchEvent(new Event('keydown'))
  expect(tell).toHaveBeenLastCalledWith({ type: 'look', on: true, idle: 0 })
  hide(true)
  expect(tell).toHaveBeenLastCalledWith({ type: 'look', on: false, idle: 0 })
})

test('a phone is read with no hand on it, until its page is put away', () => {
  vi.spyOn(window, 'matchMedia').mockReturnValue({ matches: true } as MediaQueryList)
  const tell = vi.fn()
  stop = watchLook(tell)
  vi.advanceTimersByTime(600_000)
  expect(tell).toHaveBeenCalledTimes(1)
  hide(true)
  expect(tell).toHaveBeenLastCalledWith({ type: 'look', on: false, idle: 0 })
})
