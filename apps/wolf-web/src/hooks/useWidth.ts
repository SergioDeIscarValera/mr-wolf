import { createContext, useCallback, useContext, useState } from 'react'

/** The width there is for what is about to be drawn, where who draws it knows. */
export const Room = createContext(0)

/** How wide the element given the returned ref is, kept up as it is resized: the `Room` there is, until measured. */
export function useWidth<T extends HTMLElement>(): [(element: T | null) => void, number] {
  const [width, setWidth] = useState(useContext(Room))
  const ref = useCallback((element: T | null) => {
    if (!element) return
    const observer = new ResizeObserver(([entry]) => setWidth(Math.round(entry.contentRect.width)))
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  return [ref, width]
}
