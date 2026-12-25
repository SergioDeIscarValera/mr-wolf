import type { Look } from '@/contracts.gen'

/** Under a mouse, a page stays in sight long after its person left: this long with no sign of them. */
const GONE_MS = 60_000
const SIGNS = ['pointermove', 'pointerdown', 'keydown', 'wheel', 'focus'] as const

/**
 * Tells, now and each time it changes, whether somebody is there to see this page. A phone puts
 * out its own screen, so what it shows is being looked at. Returns what to call to stop.
 */
export function watchLook(tell: (look: Look) => void) {
  const alone = !window.matchMedia('(pointer: coarse)').matches
  let on: boolean | undefined
  let leaving: ReturnType<typeof setTimeout>
  const set = (next: boolean, idle = 0) => {
    if (next === on) return
    on = next
    tell({ type: 'look', on, idle })
  }
  const look = () => {
    clearTimeout(leaving)
    set(!document.hidden)
    if (on && alone) leaving = setTimeout(() => set(false, GONE_MS / 1000), GONE_MS)
  }
  look()
  document.addEventListener('visibilitychange', look)
  for (const sign of SIGNS) window.addEventListener(sign, look, { passive: true })
  return () => {
    clearTimeout(leaving)
    document.removeEventListener('visibilitychange', look)
    for (const sign of SIGNS) window.removeEventListener(sign, look)
  }
}
