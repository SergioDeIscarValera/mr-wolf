import { useCallback, useState } from 'react'

function kept(key: string): boolean {
  try {
    return localStorage.getItem(key) === 'yes'
  } catch {
    return false
  }
}

/** A yes or a no that this browser remembers, no until somebody says yes. */
export function useKept(key: string): [boolean, (next: boolean) => void] {
  const [value, setValue] = useState(() => kept(key))
  const keep = useCallback(
    (next: boolean) => {
      setValue(next)
      try {
        localStorage.setItem(key, next ? 'yes' : 'no')
      } catch {
        // A browser that keeps nothing still does as told until it is closed.
      }
    },
    [key],
  )
  return [value, keep]
}
