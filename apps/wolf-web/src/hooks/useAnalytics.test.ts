import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import type { Analytics } from '@/contracts.gen'
import { readAnalytics, useAnalytics } from '@/hooks/useAnalytics'
import { api } from '@/lib/api'

const reading = (generated_at: number, turns = 0): Analytics => ({
  generated_at,
  sessions: [],
  turns: Array.from({ length: turns }, (_, index) => ({ session: 's', project: 'car', model: 'm', at: index, seconds: 1, outcome: 'completed', tools: 0, sender: 'person' })),
  tokens: [],
  tools: [],
  files: [],
  commits: [],
  pulls: [],
})

afterEach(() => vi.useRealTimers())

test('a reading that changed nothing keeps the tables it had, and only the time it was read moves on', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  const read = vi.spyOn(api, 'analytics').mockResolvedValueOnce(reading(100)).mockResolvedValueOnce(reading(160)).mockResolvedValueOnce(reading(220, 1))
  const { result } = renderHook(() => useAnalytics())
  await waitFor(() => expect(result.current.readAt).toBe(100))
  const first = result.current.analytics
  await act(() => vi.advanceTimersByTimeAsync(60_000))
  await waitFor(() => expect(result.current.readAt).toBe(160))
  expect(result.current.analytics).toBe(first)
  await act(() => vi.advanceTimersByTimeAsync(60_000))
  await waitFor(() => expect(result.current.readAt).toBe(220))
  expect(result.current.analytics?.turns).toHaveLength(1)
  expect(read).toHaveBeenCalledTimes(3)
})

test('the view opens on the last reading, and two that ask at once share one', async () => {
  const read = vi.spyOn(api, 'analytics').mockReset().mockResolvedValue(reading(300, 2))
  await Promise.all([readAnalytics(), readAnalytics()])
  expect(read).toHaveBeenCalledTimes(1)
  const { result } = renderHook(() => useAnalytics())
  expect(result.current.analytics?.turns).toHaveLength(2)
  expect(result.current.reading).toBe(true)
  await waitFor(() => expect(result.current.reading).toBe(false))
})
