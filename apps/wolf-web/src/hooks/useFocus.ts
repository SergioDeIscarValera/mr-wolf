import { useCallback, useEffect, useState } from 'react'

const PHONE = '(pointer: coarse) and ((width < 48rem) or (height < 30rem))'

/** Whether this is a phone, whichever way it is held. */
export const onPhone = () => matchMedia(PHONE).matches

/** Whether a board has the whole screen to itself, and how to give it or take it: only as the person presses something. */
export function useFocus(): [boolean, (on: boolean) => void] {
  const [focused, setFocused] = useState(false)
  const focus = useCallback((on: boolean) => {
    setFocused(on)
    // An iPhone keeps the bars of its browser: there only those of the page go.
    if (on) void document.documentElement.requestFullscreen?.({ navigationUI: 'hide' }).catch(() => {})
    else if (document.fullscreenElement) void document.exitFullscreen().catch(() => {})
  }, [])
  useEffect(() => {
    // The phone has its own way out.
    const change = () => {
      if (!document.fullscreenElement) setFocused(false)
    }
    document.addEventListener('fullscreenchange', change)
    return () => document.removeEventListener('fullscreenchange', change)
  }, [])
  return [focused, focus]
}
