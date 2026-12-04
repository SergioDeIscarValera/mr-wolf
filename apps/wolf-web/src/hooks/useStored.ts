import { useCallback, useState } from 'react'

function stored<T>(key: string, fallback: T): T {
  try {
    const held = localStorage.getItem(key)
    return held === null ? fallback : (JSON.parse(held) as T)
  } catch {
    return fallback
  }
}

/** A value this browser remembers under `key`: `fallback` until it holds one. */
export function useStored<T>(key: string, fallback: T): [T, (change: (held: T) => T) => void] {
  const [value, setValue] = useState(() => stored(key, fallback))
  const store = useCallback(
    (change: (held: T) => T) =>
      setValue((held) => {
        const next = change(held)
        try {
          localStorage.setItem(key, JSON.stringify(next))
        } catch {
          // A browser that keeps nothing still does as told until it is closed.
        }
        return next
      }),
    [key],
  )
  return [value, store]
}
