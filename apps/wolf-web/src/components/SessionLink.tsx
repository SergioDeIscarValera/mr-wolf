import { Icon } from '@/components/Icon'
import { Initials } from '@/components/people/Initials'
import { Spinner } from '@/components/Spinner'
import type { SessionInfo } from '@/contracts.gen'
import { nameOf, usePeople } from '@/hooks/usePeople'
import { unread } from '@/lib/attention'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

interface Props {
  session: SessionInfo
  selected: boolean
  onSelect: () => void
}

/** A session as a row names it: what it is doing, its name, and the job that started it. */
export function SessionLink({ session, selected, onSelect }: Props) {
  const news = unread(session, selected)
  const { me, several, person } = usePeople()
  const opener = several && session.owner && session.owner !== me?.id ? person(session.owner) : undefined
  return (
    <button
      aria-current={selected}
      className="flex min-w-0 flex-1 items-center gap-2 px-2 py-1.5 text-left outline-none pointer-coarse:py-2.5"
      onClick={onSelect}
    >
      <Mark session={session} unread={news} />
      <span className={cn('truncate', !session.title && 'text-muted-foreground', news && 'font-medium')}>
        {session.title ?? t('side.session.new')}
      </span>
      {session.job && (
        <span title={t('side.session.job', { name: session.job })} className="ml-auto flex">
          <Icon name="schedule" className="text-[0.875rem]! text-muted-foreground" />
          <span className="sr-only">{t('side.session.job', { name: session.job })}</span>
        </span>
      )}
      {opener && <Initials person={opener} label={t('side.session.of', { name: nameOf(opener) })} className={session.job ? '' : 'ml-auto'} />}
    </button>
  )
}

/** What a session is doing, before its name: waiting for the person, working, in a turn or beside it, unread, or nothing.
 * `quiet` leaves the colour to those that need the person. */
export function Mark({ session, unread, quiet }: { session: SessionInfo; unread: boolean; quiet?: boolean }) {
  const said = session.waiting
    ? t('side.session.waiting')
    : session.background
      ? t('side.session.background')
      : unread
        ? t('side.session.unread')
        : ''
  return (
    <span className="grid size-4 shrink-0 place-items-center" title={said || undefined}>
      {session.waiting ? (
        <Icon name="help" className="text-[1rem]! text-warning" />
      ) : session.state === 'busy' ? (
        <Spinner className={cn('size-3.5', quiet ? 'text-muted-foreground' : 'text-primary')} />
      ) : session.background ? (
        // Still: it may last for hours, and one that turns keeps the browser at work all along.
        <Spinner className="size-3.5 animate-none text-muted-foreground" />
      ) : (
        <span className={cn('rounded-full', unread ? 'size-2 bg-primary' : 'size-1.5 bg-muted-foreground/60')} />
      )}
      {said && <span className="sr-only">{said}</span>}
    </span>
  )
}
