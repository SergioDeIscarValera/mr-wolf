import { useState } from 'react'
import { Icon } from '@/components/Icon'
import { Name } from '@/components/Name'
import { Pin } from '@/components/Pin'
import { actions, row, small } from '@/components/row'
import { SessionRow } from '@/components/SessionRow'
import type { SessionInfo } from '@/contracts.gen'
import { calls } from '@/lib/attention'
import { cn } from '@/lib/utils'
import { t } from '@/lib/i18n'

interface Props {
  name: string
  /** The sessions open in it, in the order they are listed. */
  sessions: SessionInfo[]
  open: boolean
  pinned: boolean
  /** The sessions kept at the top of the list, by id. */
  pinnedSessions: string[]
  selected?: string
  onToggle: () => void
  onSelect: (id: string) => void
  onOpen: () => void
  onClose: (session: SessionInfo) => void
  onPin: () => void
  onPinSession: (id: string) => void
  onRename: (next: string) => void
  onDelete: () => void
}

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
                  {sessions.some((session) => calls(session, session.id === selected)) && (
                    <span className="size-1.5 rounded-full bg-primary" />
                  )}
                  {sessions.length}
                </span>
              )}
            </button>
            <span className={cn(actions, 'mr-0.5')}>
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
            {/* Under a finger it waits with the others, unless it has something to say. */}
            <Pin
              pinned={props.pinned}
              name={name}
              className={cn(!more && !props.pinned && 'pointer-coarse:hidden')}
              onToggle={props.onPin}
            />
          </>
        )}
      </div>
      {open && (
        <ul className="mt-0.5 mb-1 ml-3.5 border-l pl-1.5">
          {sessions.map((session) => (
            <SessionRow
              key={session.id}
              session={session}
              selected={session.id === selected}
              pinned={props.pinnedSessions.includes(session.id)}
              onSelect={() => onSelect(session.id)}
              onClose={() => onClose(session)}
              onPin={() => props.onPinSession(session.id)}
            />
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
