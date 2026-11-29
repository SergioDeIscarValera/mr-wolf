import { type KeyboardEvent, useState } from 'react'
import { Icon } from '@/components/Icon'
import { Spinner } from '@/components/Spinner'
import type { SessionInfo } from '@/contracts.gen'
import { cn } from '@/lib/utils'
import { t } from '@/lib/i18n'

interface Props {
  name: string
  /** The sessions open in it, the last one touched first. */
  sessions: SessionInfo[]
  open: boolean
  selected?: string
  onToggle: () => void
  onSelect: (id: string) => void
  onOpen: () => void
  onClose: (session: SessionInfo) => void
  onRename: (next: string) => void
  onDelete: () => void
}

const small =
  'grid size-6 shrink-0 place-items-center rounded-md text-muted-foreground outline-none hover:bg-background hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:size-9'
const row = 'group flex items-center rounded-md hover:bg-accent focus-within:bg-accent'
const actions = 'mr-1 hidden gap-0.5 group-hover:flex group-focus-within:flex pointer-coarse:flex'

/** A project and, folded under it, the sessions working in it. */
export function ProjectGroup(props: Props) {
  const { name, sessions, open, selected, onToggle, onSelect, onOpen, onClose } = props
  const [renaming, setRenaming] = useState(false)
  const [more, setMore] = useState(false)

  return (
    <li>
      <div className={row}>
        {renaming ? (
          <Name
            label={t('side.project.rename.field', { name })}
            held={name}
            onDone={() => setRenaming(false)}
            onName={(next) => {
              if (next !== name) props.onRename(next)
              setRenaming(false)
            }}
          />
        ) : (
          <>
            <button
              aria-expanded={open}
              className="flex min-w-0 flex-1 items-center gap-1.5 py-1.5 pr-2 pl-1 text-left outline-none pointer-coarse:py-2.5"
              onClick={onToggle}
            >
              <Icon
                name="chevron_right"
                className={cn('text-[1.125rem]! text-muted-foreground transition-transform', open && 'rotate-90')}
              />
              <Icon name="folder" className="text-[1.125rem]! text-muted-foreground" />
              <span className="truncate font-medium">{name}</span>
              {!open && sessions.length > 0 && (
                <span className="ml-auto flex items-center gap-1.5 text-xs text-muted-foreground tabular-nums">
                  {/* Folded, it still says that something inside is for the person. */}
                  {sessions.some((session) => marked(session, selected)) && (
                    <span className="size-1.5 rounded-full bg-primary" />
                  )}
                  {sessions.length}
                </span>
              )}
            </button>
            <span className={actions}>
              <button aria-label={t('side.session.new.in', { name })} title={t('side.session.new')} className={small} onClick={onOpen}>
                <Icon name="add" className="text-[1.125rem]!" />
              </button>
              {/* Under a finger three buttons leave no room for the name: two wait behind a third. */}
              <span className={cn('contents', !more && 'pointer-coarse:hidden')}>
                <button aria-label={t('side.project.rename.of', { name })} title={t('side.project.rename')} className={small} onClick={() => setRenaming(true)}>
                  <Icon name="edit" className="text-[1rem]!" />
                </button>
                <button aria-label={t('side.project.bin.of', { name })} title={t('side.project.bin')} className={small} onClick={props.onDelete}>
                  <Icon name="delete" className="text-[1rem]!" />
                </button>
              </span>
              <button
                aria-label={t('side.project.more', { name })}
                aria-expanded={more}
                className={cn(small, 'hidden pointer-coarse:grid')}
                onClick={() => setMore(!more)}
              >
                <Icon name="more_horiz" className="text-[1.125rem]!" />
              </button>
            </span>
          </>
        )}
      </div>
      {open && (
        <ul className="mt-0.5 mb-1 ml-3.5 border-l pl-1.5">
          {sessions.map((session) => (
            <li key={session.id} className={cn(row, session.id === selected && 'bg-accent')}>
              <button
                aria-current={session.id === selected}
                className="flex min-w-0 flex-1 items-center gap-2 px-2 py-1.5 text-left outline-none pointer-coarse:py-2.5"
                onClick={() => onSelect(session.id)}
              >
                <Mark session={session} unread={unread(session, selected)} />
                <span
                  className={cn(
                    'truncate',
                    !session.title && 'text-muted-foreground',
                    unread(session, selected) && 'font-medium',
                  )}
                >
                  {session.title ?? t('side.session.new')}
                </span>
                {session.job && (
                  <span title={t('side.session.job', { name: session.job })} className="ml-auto flex">
                    <Icon name="schedule" className="text-[0.875rem]! text-muted-foreground" />
                    <span className="sr-only">{t('side.session.job', { name: session.job })}</span>
                  </span>
                )}
              </button>
              <span className={actions}>
                <button
                  aria-label={t('side.session.close.of', { title: session.title ?? t('side.session.new') })}
                  title={t('side.session.close')}
                  className={small}
                  onClick={() => onClose(session)}
                >
                  <Icon name="close" className="text-[1rem]!" />
                </button>
              </span>
            </li>
          ))}
          <li>
            <button
              className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:bg-accent pointer-coarse:py-2.5"
              onClick={onOpen}
            >
              <Icon name="add" className="text-[1rem]!" />
              {t('side.session.new')}
            </button>
          </li>
        </ul>
      )}
    </li>
  )
}

/** The session being looked at is being read: what it holds is not news. */
const unread = (session: SessionInfo, selected?: string) =>
  Boolean(session.unread) && session.id !== selected
const marked = (session: SessionInfo, selected?: string) =>
  Boolean(session.waiting) || unread(session, selected)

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

interface NameProps {
  label: string
  /** The name it has now, when it has one. */
  held?: string
  onName: (name: string) => void
  onDone: () => void
}

/** A name typed in place: Enter takes it, Escape or leaving the field drops it. */
export function Name({ label, held = '', onName, onDone }: NameProps) {
  const [name, setName] = useState(held)
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Enter' && name.trim()) onName(name.trim())
    if (event.key === 'Escape') onDone()
  }
  return (
    <input
      autoFocus
      aria-label={label}
      placeholder={t('side.name.hint')}
      className="mx-1 my-0.5 h-7 min-w-0 flex-1 rounded-md border border-ring/60 bg-background px-2 text-base outline-none placeholder:text-muted-foreground md:text-sm"
      value={name}
      onChange={(event) => setName(event.target.value)}
      onKeyDown={onKeyDown}
      onBlur={onDone}
      onFocus={(event) => event.target.select()}
    />
  )
}
