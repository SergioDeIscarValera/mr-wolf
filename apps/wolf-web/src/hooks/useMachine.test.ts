import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { MachineReading } from '@/contracts.gen'
import { useMachine } from '@/hooks/useMachine'
import { api } from '@/lib/api'

type Socket = { onopen?: () => void; onmessage?: (message: { data: string }) => void; onclose?: () => void; close: () => void }
let sockets: Socket[]

const reading = (at: number) =>
  ({ at, cpu: { used: at / 1000 }, processes: [], sessions: [] }) as unknown as MachineReading

function hide(hidden: boolean) {
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden })
  document.dispatchEvent(new Event('visibilitychange'))
}

beforeEach(() => {
  vi.useFakeTimers()
  hide(false)
  sockets = []
  vi.spyOn(api, 'machine').mockImplementation(() => {
    const socket: Socket = { close: vi.fn(() => socket.onclose?.()) }
    sockets.push(socket)
    return socket as unknown as WebSocket
  })
})

afterEach(cleanup)

test('the readings of the last minute are kept, the newest last', () => {
  const { result } = renderHook(() => useMachine())
  act(() => {
    for (const at of [100, 130, 161, 170]) sockets[0].onmessage?.({ data: JSON.stringify(reading(at)) })
  })
  expect(result.current.reading?.at).toBe(170)
  expect(result.current.history.map(({ at }) => at)).toEqual([130, 161, 170])
})

test('a page hidden stops the readings and shown again starts them', () => {
  const { unmount } = renderHook(() => useMachine())
  act(() => hide(true))
  expect(sockets[0].close).toHaveBeenCalled()
  act(() => vi.advanceTimersByTime(10_000))
  expect(sockets).toHaveLength(1)
  act(() => hide(false))
  expect(sockets).toHaveLength(2)
  unmount()
  expect(sockets[1].close).toHaveBeenCalled()
  act(() => vi.advanceTimersByTime(10_000))
  expect(sockets).toHaveLength(2)
})

test('a stream that drops is opened again', () => {
  const { result } = renderHook(() => useMachine())
  act(() => sockets[0].onopen?.())
  expect(result.current.connected).toBe(true)
  act(() => sockets[0].onclose?.())
  expect(result.current.connected).toBe(false)
  act(() => vi.advanceTimersByTime(2000))
  expect(sockets).toHaveLength(2)
})
