import { type PointerEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import { Icon } from '@/components/Icon'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

interface Props {
  label: string
  onUnlock: () => void
  children: ReactNode
}

/** How far the knob can go along its track. */
const room = (knob: HTMLElement) => knob.parentElement!.clientWidth - knob.offsetWidth - 2 * knob.offsetLeft

/**
 * What covers the page while the phone is at the ear. It is black, and opens only when it is slid
 * from one end to the other: an ear or a cheek touches and rests, and does not do that.
 */
export function CallLock({ label, onUnlock, children }: Props) {
  const cover = useRef<HTMLElement>(null)
  /** Where the finger took the knob, and how far it has it. */
  const [from, setFrom] = useState<number>()
  const [moved, setMoved] = useState(0)
  // The bars of the browser and of the phone are touched by an ear too. An iPhone keeps them.
  const fill = () => void cover.current?.requestFullscreen?.({ navigationUI: 'hide' }).catch(() => {})
  useEffect(() => {
    fill()
    // Left to the browser, a quick slide goes on after the finger, and it takes the next touch for the end of it.
    const keep = (event: TouchEvent) => event.preventDefault()
    const covering = cover.current
    covering?.addEventListener('touchstart', keep, { passive: false })
    return () => covering?.removeEventListener('touchstart', keep)
  }, [])

  const letGo = () => {
    setFrom(undefined)
    setMoved(0)
  }
  const knob = {
    onPointerDown: (event: PointerEvent<HTMLElement>) => {
      event.currentTarget.setPointerCapture(event.pointerId)
      setFrom(event.clientX)
    },
    onPointerMove: ({ clientX, currentTarget }: PointerEvent<HTMLElement>) => {
      if (from !== undefined) setMoved(Math.max(0, Math.min(clientX - from, room(currentTarget))))
    },
    // Only once the finger is up: what is under it is a button of the call.
    onPointerUp: ({ currentTarget }: PointerEvent<HTMLElement>) => (moved === room(currentTarget) ? onUnlock() : letGo()),
    onPointerCancel: letGo,
  }

  return (
    <section
      ref={cover}
      aria-label={label}
      className="fixed inset-0 z-50 flex touch-none flex-col items-center justify-between bg-black px-6 pt-[22vh] pb-[max(3rem,env(safe-area-inset-bottom))] text-white/60 select-none"
      onPointerUp={fill}
    >
      <div className="flex max-w-full flex-col items-center gap-1 text-center">{children}</div>
      <div className="relative flex h-16 w-full max-w-72 items-center rounded-full bg-white/10 p-1">
        <button
          aria-label={t('call.unlock')}
          className={cn(
            'z-10 grid size-14 shrink-0 place-items-center rounded-full bg-white/25 text-white outline-none focus-visible:ring-2 focus-visible:ring-white',
            from === undefined && 'transition-[translate]',
          )}
          style={{ translate: `${moved}px` }}
          // A press with no finger in it is of a keyboard or of a screen reader.
          onClick={({ detail }) => detail === 0 && onUnlock()}
          {...knob}
        >
          <Icon name="lock" className="text-[1.5rem]!" />
        </button>
        <span aria-hidden className="flex-1 pr-4 text-center text-sm">
          {t('call.unlock')}
        </span>
      </div>
    </section>
  )
}
