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

test('the browser picked last is the one the next session opens with, while it is still offered', () => {
  const offered = { ...OPTIONS, browsers: ['server', 'laptop'], browser: 'server' }
  const { result } = renderHook(() => useChoice(offered))
  // Nothing picked: the session takes what the deployment gives.
  expect(result.current.browser).toBeUndefined()
  act(() => result.current.choose({ browser: 'laptop' }))
  expect(renderHook(() => useChoice(offered)).result.current.browser).toBe('laptop')
  act(() => result.current.choose({ browser: '' }))
  expect(renderHook(() => useChoice(offered)).result.current.browser).toBe('')

  act(() => result.current.choose({ browser: 'laptop' }))
  const without = { ...OPTIONS, browsers: ['server'], browser: 'server' }
  expect(renderHook(() => useChoice(without)).result.current.browser).toBeUndefined()
})

test('whoever picked a level stays on it when what stands behind it changes', () => {
  const on = (model: string): Options => ({ ...OPTIONS, levels: [{ name: 'High', model, effort: 'medium' }] })
  const { result, rerender } = renderHook((options) => useChoice(options), { initialProps: on('opus') })
  act(() => result.current.choose({ model: 'opus', effort: 'medium' }))
  rerender(on('haiku'))
  expect(result.current.model?.id).toBe('haiku')
  // Chosen on its own, a model is that model.
  act(() => result.current.choose({ model: 'opus', effort: 'high' }))
  rerender(on('haiku'))
  expect([result.current.model?.id, result.current.effort]).toEqual(['opus', 'high'])
})
