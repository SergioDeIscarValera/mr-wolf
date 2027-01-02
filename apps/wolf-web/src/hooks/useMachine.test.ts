import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { MachineReading } from '@/contracts.gen'
import { reachMachine, useMachine } from '@/hooks/useMachine'
import { api } from '@/lib/api'

type Socket = { onopen?: () => void; onmessage?: (message: { data: string }) => void; onclose?: () => void; close: () => void }
let sockets: Socket[]

const reading = (at: number) =>
  ({
    at,
    cpu: { used: at / 1000, temperature: 61 },
    memory: { total: 16, available: 4 },
    gpus: [{ busy: 0.2, temperature: 40 }, { busy: null, temperature: 70 }],
    traffic: { received: 2, sent: 1, read: 5, written: 3 },
  }) as unknown as MachineReading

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

test('what the last minute measured is kept, the newest last', () => {
  const { result } = renderHook(() => useMachine())
  act(() => {
    for (const at of [100, 130, 161, 170]) sockets[0].onmessage?.({ data: JSON.stringify(reading(at)) })
  })
  expect(result.current.reading?.at).toBe(170)
  expect(result.current.history.map(({ at }) => at)).toEqual([130, 161, 170])
  expect(result.current.history[2]).toEqual({ at: 170, cpu: 0.17, memory: 0.75, gpu: 0.2, heat: 70, network: 3, disk: 8 })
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

test('a stream opened ahead is the one the view takes, with what it already heard', () => {
  reachMachine()
  reachMachine()
  sockets[0].onmessage?.({ data: JSON.stringify(reading(100)) })
  const { result } = renderHook(() => useMachine())
  expect(sockets).toHaveLength(1)
  expect(result.current.reading?.at).toBe(100)
  act(() => sockets[0].onmessage?.({ data: JSON.stringify(reading(101)) }))
  expect(result.current.history).toHaveLength(2)
  act(() => vi.advanceTimersByTime(10_000))
  expect(sockets[0].close).not.toHaveBeenCalled()
})

test('a stream opened ahead that no view takes is closed', () => {
  reachMachine()
  vi.advanceTimersByTime(3000)
  expect(sockets[0].close).toHaveBeenCalled()
  renderHook(() => useMachine())
  expect(sockets).toHaveLength(2)
})

test('who asks for fewer readings leaves the stream opened ahead alone', () => {
  reachMachine()
  renderHook(() => useMachine(5))
  expect(api.machine).toHaveBeenLastCalledWith(5)
  expect(sockets).toHaveLength(2)
})
