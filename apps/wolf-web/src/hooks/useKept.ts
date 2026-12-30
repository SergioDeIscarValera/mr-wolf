import { useCallback, useState } from 'react'

export function kept(key: string): boolean {
  try {
    return localStorage.getItem(key) === 'yes'
  } catch {
    return false
  }
}

export function keep(key: string, value: boolean) {
  try {
    localStorage.setItem(key, value ? 'yes' : 'no')
  } catch {
    // A browser that keeps nothing still does as told until it is closed.
  }
}

/** A yes or a no that this browser remembers, no until somebody says yes. */
export function useKept(key: string): [boolean, (next: boolean) => void] {
  const [value, setValue] = useState(() => kept(key))
  const change = useCallback(
    (next: boolean) => {
      setValue(next)
      keep(key, next)
    },
    [key],
  )
  return [value, change]
}
