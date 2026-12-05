import { useState } from 'react'
import { Icon } from '@/components/Icon'
import { More } from '@/components/More'
import { Name } from '@/components/Name'
import { Pin } from '@/components/Pin'
import { actions, row, small } from '@/components/row'
import { Spinner } from '@/components/Spinner'
import type { SessionInfo } from '@/contracts.gen'
import { unread } from '@/lib/attention'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

// The longest name the contract takes.
const NAME_LENGTH = 60

interface Props {
  session: SessionInfo
  selected: boolean
  pinned: boolean
  onSelect: () => void
  onClose: () => void
  onPin: () => void
  onRename: (title: string) => void
}

/** A session under its project: what it is doing, its name, and what can be done with it. */
export function SessionRow({ session, selected, pinned, onSelect, onClose, onPin, onRename }: Props) {
  const [renaming, setRenaming] = useState(false)
  const [more, setMore] = useState(false)
  const title = session.title ?? t('side.session.new')
  const news = unread(session, selected)

  if (renaming)
    return (
      <li className={row}>
        <Name
          label={t('side.session.rename.field', { title })}
          held={session.title ?? ''}
          limit={NAME_LENGTH}
          onDone={() => setRenaming(false)}
          onName={(next) => {
            if (next !== session.title) onRename(next)
            setRenaming(false)
          }}
        />
      </li>
    )
  return (
    <li className={cn(row, selected && 'bg-accent')}>
      <button
        aria-current={selected}
        className="flex min-w-0 flex-1 items-center gap-2 px-2 py-1.5 text-left outline-none pointer-coarse:py-2.5"
        onClick={onSelect}
      >
        <Mark session={session} unread={news} />
        <span className={cn('truncate', !session.title && 'text-muted-foreground', news && 'font-medium')}>
          {title}
        </span>
        {session.job && (
          <span title={t('side.session.job', { name: session.job })} className="ml-auto flex">
            <Icon name="schedule" className="text-[0.875rem]! text-muted-foreground" />
            <span className="sr-only">{t('side.session.job', { name: session.job })}</span>
          </span>
        )}
      </button>
      <span className={cn(actions, 'mr-0.5')}>
        <span className={cn('contents', !more && 'pointer-coarse:hidden')}>
          <button
            aria-label={t('side.session.rename.of', { title })}
            title={t('side.session.rename')}
            className={small}
            onClick={() => setRenaming(true)}
          >
            <Icon name="edit" className="text-[1rem]!" />
          </button>
        </span>
        <button
          aria-label={t('side.session.close.of', { title })}
          title={t('side.session.close')}
          className={small}
          onClick={onClose}
        >
          <Icon name="close" className="text-[1rem]!" />
        </button>
        <More label={t('side.session.more', { title })} open={more} onToggle={() => setMore(!more)} />
      </span>
      <Pin
        pinned={pinned}
        name={title}
        className={cn(!more && !pinned && 'pointer-coarse:hidden')}
        onToggle={onPin}
      />
    </li>
  )
}

/** What a session is doing, before its name: waiting for the person, working, unread, or nothing. */
function Mark({ session, unread }: { session: SessionInfo; unread: boolean }) {
  const said = session.waiting ? t('side.session.waiting') : unread ? t('side.session.unread') : ''
  return (
    <span className="grid size-4 shrink-0 place-items-center" title={said || undefined}>
      {session.waiting ? (
        <Icon name="help" className="text-[1rem]! text-warning" />
      ) : session.state === 'busy' ? (
        <Spinner className="size-3.5 text-primary" />
      ) : (
        <span className={cn('rounded-full', unread ? 'size-2 bg-primary' : 'size-1.5 bg-muted-foreground/60')} />
      )}
      {said && <span className="sr-only">{said}</span>}
    </span>
  )
}
