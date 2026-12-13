import { type PointerEvent, useCallback, useState } from 'react'

interface Held<T> {
  item: T
  x: number
  y: number
}

/** What the pointer is over, and where in the chart: the readout follows it. */
export function useHover<T>() {
  const [held, setHeld] = useState<Held<T>>()
  const show = useCallback((item: T, event: PointerEvent<Element>) => {
    const frame = event.currentTarget.closest('[data-chart]')?.getBoundingClientRect()
    if (!frame) return
    setHeld({ item, x: event.clientX - frame.left, y: event.clientY - frame.top })
  }, [])
  const hide = useCallback(() => setHeld(undefined), [])
  return { held, show, hide }
}
