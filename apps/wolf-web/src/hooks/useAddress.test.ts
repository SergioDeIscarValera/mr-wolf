import { renderHook } from '@testing-library/react'
import { act } from 'react'
import { expect, test, vi } from 'vitest'
import { useAddress } from '@/hooks/useAddress'
import type { Address } from '@/lib/address'

const page = (answer: (asked: Address) => unknown) =>
  renderHook(({ shown, loaded }: { shown: Address; loaded: boolean }) => useAddress(shown, loaded, answer, async () => {}), {
    initialProps: { shown: {}, loaded: false },
  })

test('an address is answered once there is something to answer it with', () => {
  history.replaceState(null, '', '/car/a1')
  const answer = vi.fn()
  const { rerender } = page(answer)
  expect(answer).not.toHaveBeenCalled()
  rerender({ shown: {}, loaded: true })
  expect(answer).toHaveBeenCalledExactlyOnceWith({ project: 'car', session: 'a1' })
})

test('whoever moved on before the page was loaded stays where they went', () => {
  const answer = vi.fn()
  const { result, rerender } = page(answer)
  act(() => result.current())
  rerender({ shown: { board: 'analytics' }, loaded: false })
  rerender({ shown: { board: 'analytics' }, loaded: true })
  expect(answer).not.toHaveBeenCalled()
  expect(location.pathname).toBe('/.analytics')
})
