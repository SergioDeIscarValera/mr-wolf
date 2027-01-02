import { type ReactNode, useEffect, useRef } from 'react'
import { usePull } from '@/hooks/usePull'
import { useStored } from '@/hooks/useStored'
import { t } from '@/lib/i18n'
import { isBeside, type Shape } from '@/lib/shape'
import { cn } from '@/lib/utils'

// A row of cards and the handle under it.
const ROW_PX = 55

interface Props {
  shape?: Shape
  /** Over the cards, where they have a side of their own. */
  header: ReactNode
  /** At the end of the row of cards: whole, they say it themselves. */
  next: ReactNode
  children: ReactNode
}

/** The cards: whole where there is room, one under another beside a chat with little height, and on a phone a row that a finger pulls down to half the screen. */
export function Deck({ shape, header, next, children }: Props) {
  const [open, setOpen] = useStored('wolf.control.open', false)
  const section = useRef<HTMLElement>(null)
  const list = useRef<HTMLUListElement>(null)
  const handle = useRef<HTMLButtonElement>(null)
  const tall = shape === 'tall'
  const beside = isBeside(shape)
  const pulled = usePull(section, {
    takes: (target, way) => {
      if (!tall || open === (way === 'down')) return false
      const { scrollHeight = 0, scrollTop = 0, clientHeight = 0 } = list.current ?? {}
      // Cards that do not all fit scroll under the finger first, up to the last of them.
      return !open || scrollHeight - scrollTop - clientHeight < 2 || Boolean(handle.current?.contains(target))
    },
    onDrop: (flick) => {
      const { offsetHeight = 0, parentElement } = section.current ?? {}
      const half = (parentElement?.clientHeight ?? 0) / 2
      setOpen(() => (flick ? flick === 'down' : offsetHeight > (ROW_PX + half) / 2))
    },
  })
  const full = shape === 'wide' || (tall && (open || pulled !== undefined))
  useEffect(() => {
    if (!full) list.current?.querySelector('[aria-current=true]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }, [full])
  return (
    <section
      ref={section}
      aria-label={t('control.sessions')}
      data-full={full || undefined}
      style={tall ? { height: `clamp(${ROW_PX}px, ${open ? '50%' : `${ROW_PX}px`} + ${pulled ?? 0}px, 50%)` } : undefined}
      className={cn(
        'group/deck relative z-10 flex min-h-0 min-w-0 shrink-0 flex-col',
        beside ? 'w-60 group-data-wide/control:flex-1 group-data-wide/control:basis-1/2' : 'border-b',
        pulled === undefined && 'motion-safe:transition-[height] motion-safe:duration-200',
      )}
    >
      {beside && <header className="flex h-11 shrink-0 items-center gap-1.5 border-b px-2">{header}</header>}
      <div className="flex min-h-0 flex-1 items-center">
        <ul
          ref={list}
          className={cn(
            'min-w-0 flex-1 [scrollbar-width:none] gap-1 p-1 group-data-full/deck:grid group-data-full/deck:h-full group-data-full/deck:auto-rows-[4.75rem] group-data-full/deck:grid-cols-2 group-data-full/deck:content-start group-data-full/deck:gap-2 group-data-full/deck:overflow-y-auto group-data-full/deck:p-2 group-data-wide/control:grid-cols-[repeat(auto-fill,minmax(13rem,1fr))] group-data-wide/control:p-3 group-data-wide/control:pb-12',
            shape === 'flat' ? 'grid h-full auto-rows-[2.25rem] grid-cols-1 content-start overflow-y-auto' : 'flex h-11 overflow-x-auto',
          )}
        >
          {children}
        </ul>
        {!full && !beside && next}
      </div>
      {tall && (
        <button
          ref={handle}
          aria-label={t('control.whole')}
          aria-expanded={open}
          // Larger than what is seen of it, for a finger to find it.
          className="relative mx-auto grid h-2.5 w-28 shrink-0 place-items-center outline-none before:absolute before:inset-x-0 before:-top-1 before:-bottom-3 focus-visible:ring-2 focus-visible:ring-ring"
          onClick={() => setOpen((was) => !was)}
        >
          <span className="h-1 w-9 rounded-full bg-muted-foreground/50" />
        </button>
      )}
    </section>
  )
}
