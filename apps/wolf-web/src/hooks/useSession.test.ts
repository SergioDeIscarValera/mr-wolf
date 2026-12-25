import { act, renderHook } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import type { Frame } from '@/contracts.gen'
import { useSession } from '@/hooks/useSession'
import { api } from '@/lib/api'
import { Conversations } from '@/lib/conversations'

class FakeSocket {
  onopen?: () => void
  onmessage?: (message: { data: string }) => void
  onclose?: (event: { code: number }) => void
  readyState: number = WebSocket.OPEN
  send = vi.fn()
  close = vi.fn()

  receive(...frames: Frame[]) {
    this.onmessage?.({ data: JSON.stringify(frames) })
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
    sockets[0].receive(frame(1), frame(2))
    vi.advanceTimersByTime(20)
  })
  expect(result.current.dropped).toBe(false)
  expect(result.current.transcript.items.map(({ seq }) => seq)).toEqual([1, 2])

  act(() => {
    sockets[0].onclose?.({ code: 1006 })
  })
  expect(result.current.dropped).toBe(true)
  act(() => vi.advanceTimersByTime(1000))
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
  expect(result.current.dropped).toBe(true)
  unmount()
  expect(sockets[0].close).toHaveBeenCalledWith(1000)
})

test('a connection still opening is not one dropped', () => {
  const { result } = renderHook(() => useSession('a1'))
  expect(result.current.dropped).toBe(false)
  act(() => sockets[0].onopen?.())
  expect(result.current.dropped).toBe(false)
})

test('a transcript is loaded once its stream said all there was, nothing included', () => {
  const { result } = renderHook(() => useSession('a1'))
  act(() => sockets[0].onopen?.())
  expect(result.current.loaded).toBe(false)
  act(() => sockets[0].onmessage?.({ data: '[]' }))
  expect(result.current.loaded).toBe(true)
  expect(result.current.transcript.items).toEqual([])

  const other = renderHook(() => useSession('b2'))
  act(() => {
    sockets[1].receive(frame(1))
    vi.advanceTimersByTime(20)
  })
  expect(other.result.current.loaded).toBe(true)
})

test('a conversation read before shows at once, and its stream starts after what it held', () => {
  const conversations = new Conversations(8)
  const first = renderHook(() => useSession('a1', conversations))
  act(() => {
    sockets[0].receive(frame(1), frame(2))
    vi.advanceTimersByTime(20)
  })
  first.unmount()

  const again = renderHook(() => useSession('a1', conversations))
  expect(again.result.current.loaded).toBe(true)
  expect(again.result.current.transcript.items.map(({ seq }) => seq)).toEqual([1, 2])
  expect(api.stream).toHaveBeenLastCalledWith('a1', 2)
  act(() => {
    sockets[1].receive(frame(3))
    vi.advanceTimersByTime(20)
  })
  expect(again.result.current.transcript.items.map(({ seq }) => seq)).toEqual([1, 2, 3])
})

test('the server is told that somebody is there, again on each connection, and when they go', () => {
  const { unmount } = renderHook(() => useSession('a1'))
  const looked = (socket: FakeSocket) => socket.send.mock.calls.map(([look]) => JSON.parse(look))
  act(() => sockets[0].onclose?.({ code: 1006 }))
  act(() => vi.advanceTimersByTime(1000))
  act(() => sockets[1].onopen?.())
  expect(looked(sockets[1])).toEqual([{ type: 'look', on: true, idle: 0 }])
  act(() => vi.advanceTimersByTime(60_000))
  expect(looked(sockets[1])).toEqual([{ type: 'look', on: true, idle: 0 }, { type: 'look', on: false, idle: 60 }])
  unmount()
})
