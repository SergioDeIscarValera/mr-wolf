import { useCallback, useEffect, useRef, useState } from 'react'
import { watchNear } from '@/lib/near'

const PAGE = 30

/** The start of a long list, and, while there is more, what the button at its end needs to draw it. */
export function usePaged<T>(list: T[]) {
  const [shown, setShown] = useState(PAGE)
  const ref = useRef<HTMLButtonElement>(null)
  const onClick = useCallback(() => setShown((count) => count + PAGE), [])
  const rest = list.length > shown
  useEffect(() => (ref.current ? watchNear(ref.current, onClick) : undefined), [onClick, rest, shown])
  return { drawn: list.slice(0, shown), more: rest ? { ref, onClick } : undefined }
}
