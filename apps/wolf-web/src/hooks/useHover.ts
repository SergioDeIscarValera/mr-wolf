import { type MouseEvent, type PointerEvent, useCallback, useEffect, useRef, useState } from 'react'

interface Held<T> {
  item: T
  chart: Element
  x: number
  y: number
}

const chartOf = (target: EventTarget | null) => (target instanceof Element ? target.closest('[data-chart]') : null)

/**
 * What the pointer is over, and where in the chart: the readout follows it. A mouse that leaves
 * takes it away; a finger always leaves, so what it pressed stays until it presses elsewhere.
 */
export function useHover<T>() {
  const [held, setHeld] = useState<Held<T>>()
  const before = useRef(held)
  const show = useCallback((item: T, event: MouseEvent<Element>) => {
    const chart = chartOf(event.currentTarget)
    if (!chart) return
    const frame = chart.getBoundingClientRect()
    setHeld({ item, chart, x: event.clientX - frame.left, y: event.clientY - frame.top })
  }, [])
  const over = useCallback(
    (item: T) => {
      const point = (event: MouseEvent<Element>) => show(item, event)
      return { onPointerMove: point, onClick: point }
    },
    [show],
  )
  const drawing = {
    onPointerDown: ({ target, pointerId }: PointerEvent) => {
      before.current = held
      // The mark a finger comes down on keeps it: let go of, it reads each one it slides over.
      if (target instanceof Element && target.hasPointerCapture(pointerId)) target.releasePointerCapture(pointerId)
    },
    // The finger was scrolling the page, not reading the chart.
    onPointerCancel: () => setHeld(before.current),
    onPointerLeave: ({ pointerType }: PointerEvent) => {
      if (pointerType === 'mouse') setHeld(undefined)
    },
  }
  const chart = held?.chart
  useEffect(() => {
    if (!chart) return
    const drop = () => setHeld(undefined)
    const dropForAnother = ({ target }: Event) => {
      const pressed = chartOf(target)
      if (pressed && pressed !== chart) drop()
    }
    // Captured, so it comes before the mark that is pressed next, which then holds it again.
    document.addEventListener('click', drop, true)
    document.addEventListener('pointerdown', dropForAnother, true)
    return () => {
      document.removeEventListener('click', drop, true)
      document.removeEventListener('pointerdown', dropForAnother, true)
    }
  }, [chart])
  return { held, show, over, drawing }
}
