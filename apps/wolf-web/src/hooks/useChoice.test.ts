import { act, renderHook } from '@testing-library/react'
import { beforeEach, expect, test } from 'vitest'
import type { Options } from '@/contracts.gen'
import { useChoice } from '@/hooks/useChoice'

const OPTIONS: Options = {
  models: [
    { id: 'haiku', name: 'Haiku', efforts: ['low', 'medium'] },
    { id: 'opus', name: 'Opus', efforts: ['medium', 'high'] },
  ],
  model: 'opus',
  effort: 'medium',
  levels: [],
}

beforeEach(() => localStorage.clear())

test('the defaults of the API stand until something is picked', () => {
  const { result } = renderHook(() => useChoice(OPTIONS))
  expect([result.current.model?.id, result.current.effort]).toEqual(['opus', 'medium'])
})

test('a pick is remembered, and an effort the new model lacks falls to the default', () => {
  const { result } = renderHook(() => useChoice(OPTIONS))
  act(() => result.current.choose({ effort: 'high' }))
  act(() => result.current.choose({ model: 'haiku' }))
  expect([result.current.model?.id, result.current.effort]).toEqual(['haiku', 'medium'])
  expect(renderHook(() => useChoice(OPTIONS)).result.current.model?.id).toBe('haiku')
})

test('a remembered model the engine no longer offers is ignored', () => {
  localStorage.setItem('wolf.choice', JSON.stringify({ model: 'gone' }))
  expect(renderHook(() => useChoice(OPTIONS)).result.current.model?.id).toBe('opus')
})
