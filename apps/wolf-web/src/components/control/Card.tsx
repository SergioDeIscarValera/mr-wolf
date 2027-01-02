import { useEffect, useRef } from 'react'
import { RowButton } from '@/components/RowButton'
import { Mark } from '@/components/SessionLink'
import type { LastSaid, SessionInfo } from '@/contracts.gen'
import { unread } from '@/lib/attention'
import { type Standing, standingOf } from '@/lib/control'
import { t } from '@/lib/i18n'
import { placeOf } from '@/lib/place'
import { cn } from '@/lib/utils'

// Dark while all goes well: a colour is for who needs the person, and words for what it needs.
const TITLES: Record<Standing, string> = {
  waiting: 'font-medium text-foreground',
  finished: 'font-medium text-foreground',
  working: 'text-foreground/75',
  idle: 'text-muted-foreground',
}

interface Props {
  session: SessionInfo
  said?: LastSaid
  /** Its place among the cards, which is the key that shows it. */
  place: number
  shown: boolean
  onShow: (id: string) => void
  onRemove: (id: string) => void
}

/** A session at a glance: whose it is and how it stands, with words only when it has something for the person. */
export function Card({ session, said, place, shown, onShow, onRemove }: Props) {
  const card = useRef<HTMLLIElement>(null)
  const standing = standingOf(session)
  const needs = standing === 'waiting' || standing === 'finished'
  const title = session.title ?? t('side.session.new')
  useEffect(() => {
    if (shown) card.current?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }, [shown])
  return (
    <li ref={card} className="group relative flex w-24 shrink-0 group-data-beside/control:w-auto group-data-full/deck:w-auto">
      <button
        aria-label={title}
        aria-current={shown}
        title={said?.text}
        className={cn(
          'flex min-w-0 flex-1 flex-col justify-center gap-0.5 overflow-hidden rounded-lg border bg-card px-1.5 text-left outline-none group-hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset group-data-full/deck:justify-start group-data-full/deck:px-3 group-data-full/deck:py-2.5',
          standing === 'waiting' && 'border-warning bg-warning/15 group-hover:bg-warning/20',
          shown && 'border-foreground/70',
        )}
        onClick={() => onShow(session.id)}
      >
        <span className="flex items-center gap-1.5 text-xs group-data-full/deck:gap-2 group-data-full/deck:text-[length:inherit]">
          <Mark session={session} unread={unread(session, false)} quiet />
          <span className={cn('min-w-0 flex-1 truncate', TITLES[standing])}>{title}</span>
          {place <= 9 && (
            <kbd className="hidden font-mono text-[0.65rem] text-muted-foreground/70 group-hover:invisible group-data-full/deck:inline pointer-coarse:hidden">{place}</kbd>
          )}
        </span>
        <span className="hidden truncate pl-6 text-xs text-muted-foreground group-data-full/deck:block">{placeOf(session)}</span>
        {needs && said && (
          <span
            className={cn(
              'hidden truncate pl-6 text-xs group-data-full/deck:block',
              standing === 'waiting' && 'text-warning',
              said.kind === 'failure' && 'text-destructive',
            )}
          >
            {said.text}
          </span>
        )}
      </button>
      <span className="absolute top-1.5 right-1.5 hidden opacity-0 group-hover:opacity-100 focus-within:opacity-100 group-data-full/deck:flex pointer-coarse:hidden">
        <RowButton label={t('control.remove.of', { title })} hint={t('control.remove')} icon="close" onClick={() => onRemove(session.id)} />
      </span>
    </li>
  )
}
