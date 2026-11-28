import { act, renderHook } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import type { Frame } from '@/contracts.gen'
import { useSession } from '@/hooks/useSession'
import { api } from '@/lib/api'

class FakeSocket {
  onopen?: () => void
  onmessage?: (message: { data: string }) => void
  onclose?: (event: { code: number }) => void
  close = vi.fn()

  receive(frame: Frame) {
    this.onmessage?.({ data: JSON.stringify(frame) })
  }
}

const frame = (seq: number): Frame => ({ seq, event: { type: 'text', text: `Step ${seq}.` } })
let sockets: FakeSocket[]

beforeEach(() => {
  vi.useFakeTimers()
  sockets = []
  vi.spyOn(api, 'stream').mockImplementation(() => {
    sockets.push(new FakeSocket())
    return sockets.at(-1) as unknown as WebSocket
  })
})

test('a dropped connection resumes after the last frame it saw', () => {
  const { result } = renderHook(() => useSession('a1'))
  act(() => {
    sockets[0].onopen?.()
    sockets[0].receive(frame(1))
    sockets[0].receive(frame(2))
    vi.advanceTimersByTime(20)
  })
  expect(result.current.connected).toBe(true)
  expect(result.current.transcript.items.map(({ seq }) => seq)).toEqual([1, 2])

  act(() => {
    sockets[0].onclose?.({ code: 1006 })
    vi.advanceTimersByTime(1000)
  })
  expect(api.stream).toHaveBeenLastCalledWith('a1', 2)
  act(() => {
    sockets[1].receive(frame(3))
    vi.advanceTimersByTime(20)
  })
  expect(result.current.transcript.items.map(({ seq }) => seq)).toEqual([1, 2, 3])
})

test('a session that closed is not reconnected', () => {
  const { result, unmount } = renderHook(() => useSession('a1'))
  act(() => {
    sockets[0].onclose?.({ code: 1000 })
    vi.advanceTimersByTime(5000)
  })
  expect(sockets).toHaveLength(1)
  expect(result.current.connected).toBe(false)
  unmount()
  expect(sockets[0].close).toHaveBeenCalled()
})
