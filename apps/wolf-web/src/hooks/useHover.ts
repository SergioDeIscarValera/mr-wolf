import { type MouseEvent, type PointerEvent, useEffect, useRef, useState } from 'react'

interface Held {
  mark: string
  chart: Element
  x: number
  y: number
}

const nearest = (target: EventTarget | null, selector: string) => (target instanceof Element ? target.closest(selector) : null)
const chartOf = (target: EventTarget | null) => nearest(target, '[data-chart]')
const markOf = ({ target }: MouseEvent) => nearest(target, '[data-mark]')?.getAttribute('data-mark') ?? undefined

/**
 * The mark the pointer is over, by the name in its `data-mark` or as `pick` tells it, and where in
 * the chart: the readout follows it. A mouse that leaves takes it away; a finger always leaves, so
 * what it pressed stays until it presses elsewhere. The drawing listens for all of its marks.
 */
export function useHover(pick: (event: MouseEvent<Element>) => string | undefined = markOf) {
  const [held, setHeld] = useState<Held>()
  const before = useRef(held)
  const point = (event: MouseEvent<Element>) => {
    const mark = pick(event)
    const chart = chartOf(event.currentTarget)
    if (mark === undefined || !chart) return
    const frame = chart.getBoundingClientRect()
    setHeld({ mark, chart, x: event.clientX - frame.left, y: event.clientY - frame.top })
  }
  const drawing = {
    onPointerMove: point,
    onClick: point,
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
  return { held, drawing }
}
