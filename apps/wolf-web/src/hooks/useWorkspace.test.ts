import { act, cleanup, renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { SessionInfo } from '@/contracts.gen'
import { useWorkspace } from '@/hooks/useWorkspace'
import { api } from '@/lib/api'
import { told } from '@/lib/settings/told'

type Socket = { onopen?: () => void; onmessage?: (message: { data: string }) => void; onclose?: () => void; close: () => void }
let sockets: Socket[]
const SESSION: SessionInfo = { id: 'a1', project: 'car', state: 'idle' }

afterEach(cleanup)

beforeEach(() => {
  sockets = []
  vi.spyOn(api, 'projects').mockResolvedValue([{ name: 'car' }])
  vi.spyOn(api, 'sessions').mockResolvedValue([])
  vi.spyOn(api, 'jobs').mockResolvedValue([])
  vi.spyOn(api, 'people').mockResolvedValue([])
  vi.spyOn(api, 'browserStatus').mockResolvedValue({ signed_in: true })
  vi.spyOn(api, 'usage').mockResolvedValue({ usage: null, limits: {}, ceilings: {} })
  vi.spyOn(api, 'options').mockResolvedValue({ models: [], model: null, effort: 'medium', levels: [] })
  vi.spyOn(api, 'changes').mockImplementation(() => {
    sockets.push({ close: vi.fn() })
    return sockets.at(-1) as unknown as WebSocket
  })
})

test('a list is read again the moment the API says it changed, and only that list', async () => {
  const { result } = renderHook(() => useWorkspace())
  await waitFor(() => expect(result.current.projects).toEqual([{ name: 'car' }]))
  vi.mocked(api.sessions).mockResolvedValue([{ ...SESSION, waiting: true }])

  act(() => sockets[0].onmessage?.({ data: JSON.stringify({ changed: 'sessions' }) }))
  await waitFor(() => expect(result.current.sessions).toEqual([{ ...SESSION, waiting: true }]))
  expect(api.sessions).toHaveBeenCalledTimes(2)
  expect(api.projects).toHaveBeenCalledTimes(1)
  expect(api.usage).toHaveBeenCalledTimes(1)

  // The administrator turned the voice on: what a session can do is read again, and the limits.
  vi.mocked(api.options).mockResolvedValue({ models: [], model: null, effort: 'medium', levels: [], voice: true })
  act(() => sockets[0].onmessage?.({ data: JSON.stringify({ changed: 'settings' }) }))
  await waitFor(() => expect(result.current.options?.voice).toBe(true))
  await waitFor(() => expect(api.usage).toHaveBeenCalledTimes(2))

  // The browser of the server signed out of Claude.
  vi.mocked(api.browserStatus).mockResolvedValue({ signed_in: false })
  act(() => sockets[0].onmessage?.({ data: JSON.stringify({ changed: 'browser' }) }))
  await waitFor(() => expect(result.current.browser).toEqual({ signed_in: false }))
  expect(api.sessions).toHaveBeenCalledTimes(2)
})

test('after the connection drops it listens again and reads what it may have missed', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  const { result } = renderHook(() => useWorkspace())
  await waitFor(() => expect(result.current.projects).toHaveLength(1))
  vi.mocked(api.jobs).mockResolvedValue([{ id: 'j1', name: 'Morning', project: 'car', prompt: 'Check.', schedule: '0 9 * * *' }])
  const heard = vi.fn()
  told.addEventListener('change', heard, { once: true })

  act(() => sockets[0].onclose?.())
  await act(() => vi.advanceTimersByTimeAsync(1000))
  expect(sockets).toHaveLength(2)
  act(() => sockets[1].onopen?.())
  await waitFor(() => expect(result.current.jobs).toHaveLength(1))
  await waitFor(() => expect(api.options).toHaveBeenCalledTimes(2))
  expect(api.usage).toHaveBeenCalledTimes(2)
  expect(heard).toHaveBeenCalledOnce()
  vi.useRealTimers()
})

test('a read of the browser that answers late does not undo the news after it', async () => {
  const { result } = renderHook(() => useWorkspace())
  await waitFor(() => expect(result.current.projects).toHaveLength(1))
  let late: (status: { signed_in: boolean }) => void = () => {}
  vi.mocked(api.browserStatus).mockReturnValueOnce(new Promise((answer) => (late = answer)))
  act(() => sockets[0].onopen?.())

  vi.mocked(api.browserStatus).mockResolvedValue({ signed_in: false })
  act(() => sockets[0].onmessage?.({ data: JSON.stringify({ changed: 'browser' }) }))
  await waitFor(() => expect(result.current.browser).toEqual({ signed_in: false }))
  await act(async () => late({ signed_in: true }))
  expect(result.current.browser).toEqual({ signed_in: false })
})

test('a page nobody looks at asks for nothing, and reads it all when looked at again', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  const { result } = renderHook(() => useWorkspace())
  await waitFor(() => expect(result.current.loaded).toBe(true))
  await waitFor(() => expect(api.usage).toHaveBeenCalledTimes(1))

  const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(true)
  await act(() => vi.advanceTimersByTimeAsync(120_000))
  expect(api.usage).toHaveBeenCalledTimes(1)

  hidden.mockReturnValue(false)
  act(() => void document.dispatchEvent(new Event('visibilitychange')))
  await waitFor(() => expect(api.usage).toHaveBeenCalledTimes(2))
  await act(() => vi.advanceTimersByTimeAsync(30_000))
  expect(api.usage).toHaveBeenCalledTimes(3)
  vi.useRealTimers()
})

test('the people are read once listening, and again when one changes', async () => {
  const { result } = renderHook(() => useWorkspace())
  vi.mocked(api.people).mockResolvedValue([{ id: 'admin' }])
  act(() => sockets[0].onopen?.())
  await waitFor(() => expect(result.current.people).toEqual([{ id: 'admin' }]))
  vi.mocked(api.people).mockResolvedValue([{ id: 'admin' }, { id: 'm1', name: 'Mia' }])
  act(() => sockets[0].onmessage?.({ data: JSON.stringify({ changed: 'people' }) }))
  await waitFor(() => expect(result.current.people).toHaveLength(2))
})
