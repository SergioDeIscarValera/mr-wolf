import { act, renderHook } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import { useStored } from '@/hooks/useStored'

beforeEach(() => localStorage.clear())

test('what is stored is what the next page starts with', () => {
  const first = renderHook(() => useStored<string[]>('wolf.test', []))
  expect(first.result.current[0]).toEqual([])
  act(() => first.result.current[1]((held) => [...held, 'car']))
  expect(first.result.current[0]).toEqual(['car'])

  const next = renderHook(() => useStored<string[]>('wolf.test', []))
  expect(next.result.current[0]).toEqual(['car'])
})

test('a browser that keeps nothing, or keeps something else, still works', () => {
  localStorage.setItem('wolf.test', 'not json')
  const { result } = renderHook(() => useStored('wolf.test', 1))
  expect(result.current[0]).toBe(1)

  const refused = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
    throw new Error('full')
  })
  act(() => result.current[1]((held) => held + 1))
  expect(result.current[0]).toBe(2)
  refused.mockRestore()
})
