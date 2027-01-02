import { useCallback, useState } from 'react'

type Size = Pick<DOMRectReadOnly, 'width' | 'height'>

/** What `shapeOf` calls the size of the element given the returned ref: known before it is first seen, and kept up. */
export function useShape<T extends HTMLElement, Shape>(shapeOf: (size: Size) => Shape): [(element: T | null) => void, Shape | undefined] {
  const [shape, setShape] = useState<Shape>()
  const ref = useCallback(
    (element: T | null) => {
      if (!element) return
      setShape(shapeOf(element.getBoundingClientRect()))
      const observer = new ResizeObserver(([entry]) => setShape(shapeOf(entry.contentRect)))
      observer.observe(element)
      return () => observer.disconnect()
    },
    [shapeOf],
  )
  return [ref, shape]
}
