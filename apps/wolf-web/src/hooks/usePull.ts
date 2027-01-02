import { type RefObject, useEffect, useEffectEvent, useState } from 'react'

// Less than this is a finger that presses, not one that pulls.
const SLOP_PX = 8
// Let go this fast, a pull goes on the way it was going, however short it was.
const FLICK_PX_PER_MS = 0.3

type Way = 'down' | 'up'

interface Pull {
  /** Whether a finger that goes up or down from there moves the element, and not what is inside it. */
  takes: (target: Element, way: Way) => boolean
  /** It was let go of: how fast it went down, if it went fast. */
  onDrop: (flick?: Way) => void
}

/** How far down a finger has pulled the element, in pixels, while it does. */
export function usePull(element: RefObject<HTMLElement | null>, { takes, onDrop }: Pull): number | undefined {
  const [pulled, setPulled] = useState<number>()
  const takesIt = useEffectEvent(takes)
  const drop = useEffectEvent(onDrop)
  useEffect(() => {
    const box = element.current
    if (!box) return
    let from: Touch | undefined
    let pulling = false
    let last = { y: 0, at: 0, speed: 0 }
    const start = ({ touches }: TouchEvent) => {
      from = touches.length === 1 ? touches[0] : undefined
      pulling = false
    }
    const move = (event: TouchEvent) => {
      if (!from) return
      const { clientX, clientY } = event.touches[0]
      const [across, down] = [clientX - from.clientX, clientY - from.clientY]
      if (!pulling) {
        if (Math.hypot(across, down) < SLOP_PX) return
        if (Math.abs(across) > Math.abs(down) || !takesIt(event.target as Element, down > 0 ? 'down' : 'up')) {
          from = undefined
          return
        }
        pulling = true
      }
      // The browser would scroll with it, or press what is under the finger once it is lifted.
      event.preventDefault()
      last = { y: clientY, at: event.timeStamp, speed: last.at ? (clientY - last.y) / (event.timeStamp - last.at || 1) : 0 }
      setPulled(down)
    }
    const end = ({ timeStamp }: TouchEvent) => {
      if (pulling) {
        const fast = timeStamp - last.at < 100 && Math.abs(last.speed) > FLICK_PX_PER_MS
        drop(fast ? (last.speed > 0 ? 'down' : 'up') : undefined)
        setPulled(undefined)
      }
      from = undefined
      pulling = false
      last = { y: 0, at: 0, speed: 0 }
    }
    box.addEventListener('touchstart', start, { passive: true })
    box.addEventListener('touchmove', move, { passive: false })
    box.addEventListener('touchend', end)
    box.addEventListener('touchcancel', end)
    return () => {
      box.removeEventListener('touchstart', start)
      box.removeEventListener('touchmove', move)
      box.removeEventListener('touchend', end)
      box.removeEventListener('touchcancel', end)
    }
  }, [element])
  return pulled
}
