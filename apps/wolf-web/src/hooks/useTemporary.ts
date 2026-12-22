import { useEffect, useEffectEvent, useRef } from 'react'
import { api } from '@/lib/api'

/** Ends a temporary chat when the person leaves it: `end` for another place, `api.leave` with the page. */
export function useTemporary(chat: string | undefined, end: (id: string) => void) {
  const shown = useRef<string>(undefined)
  const ending = useEffectEvent(end)

  useEffect(() => {
    const left = shown.current
    shown.current = chat
    if (left && left !== chat) ending(left)
  }, [chat])

  useEffect(() => {
    if (!chat) return
    const leave = () => api.leave(chat)
    addEventListener('pagehide', leave)
    return () => removeEventListener('pagehide', leave)
  }, [chat])
}
