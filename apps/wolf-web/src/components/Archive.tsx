import { useState } from 'react'
import { Icon } from '@/components/Icon'
import { row } from '@/components/row'
import { RowButton } from '@/components/RowButton'
import { RowTools } from '@/components/RowTools'
import { SessionLink } from '@/components/SessionLink'
import type { SessionInfo } from '@/contracts.gen'
import { useKept } from '@/hooks/useKept'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

/** A project in the archive: archived itself, with all its sessions, or at work, with the ones archived. */
export interface Shelf {
  project: string
  archived: boolean
  sessions: SessionInfo[]
}

interface Props {
  /** The archived projects by name, then the projects at work that hold archived sessions. */
  shelves: Shelf[]
  /** The projects of whoever looks: only theirs are brought back, or binned. */
  mine: Set<string>
  /** Unfolded whatever this browser kept, as while searching. */
  unfolded: boolean
  selected?: string
  onSelect: (id: string) => void
  onRestore: (name: string) => void
  onDelete: (name: string) => void
  onRestoreSession: (id: string) => void
  onClose: (session: SessionInfo) => void
}

/** What was put away as concluded: folded at the end of the list, read and brought back from there. */
export function Archive({ shelves, mine, unfolded, selected, ...on }: Props) {
  const [kept, keep] = useKept('wolf.sidebar.archive')
  const [opened, setOpened] = useState<string[]>([])
  const count = shelves.reduce((sum, shelf) => sum + (shelf.archived ? 1 : shelf.sessions.length), 0)
  if (count === 0) return null
  const open = unfolded || kept
  const toggle = (project: string) =>
    setOpened((held) => (held.includes(project) ? held.filter((one) => one !== project) : [...held, project]))

  return (
    <li className="mt-2 border-t pt-2">
      <button
        aria-expanded={open}
        aria-label={t('side.archived.count', { count })}
        className="flex w-full items-center gap-1.5 rounded-md py-1.5 pr-2 pl-1 text-left text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:bg-accent pointer-coarse:py-2.5"
        onClick={() => keep(!open)}
      >
        <Icon name="chevron_right" className={cn('text-[1.125rem]! transition-transform', open && 'rotate-90')} />
        <Icon name="inventory_2" className="text-[1.125rem]!" />
        {t('side.archived')}
        <span className="ml-auto text-xs tabular-nums">{count}</span>
      </button>
      {open && (
        <ul className="mt-0.5 ml-3.5 border-l pl-1.5">
          {shelves.map(({ project, archived, sessions }) => {
            const shown = !archived || unfolded || opened.includes(project)
            return (
              <li key={project}>
                {archived ? (
                  <div className={row}>
                    <button
                      aria-expanded={shown}
                      className="flex min-w-0 flex-1 items-center gap-1.5 py-1.5 pr-2 pl-1 text-left text-muted-foreground outline-none pointer-coarse:py-2.5"
                      onClick={() => toggle(project)}
                    >
                      <Icon name="chevron_right" className={cn('text-[1.125rem]! transition-transform', shown && 'rotate-90')} />
                      <Folder name={project} />
                    </button>
                    {mine.has(project) && (
                      <RowTools>
                        <RowButton label={t('side.restore.of', { name: project })} hint={t('side.restore')} icon="unarchive" onClick={() => on.onRestore(project)} />
                        <RowButton label={t('side.project.bin.of', { name: project })} hint={t('side.project.bin')} icon="delete" onClick={() => on.onDelete(project)} />
                      </RowTools>
                    )}
                  </div>
                ) : (
                  <span className="flex min-w-0 items-center py-1.5 pr-2 pl-1 text-muted-foreground pointer-coarse:py-2.5">
                    <Folder name={project} />
                  </span>
                )}
                {shown && sessions.length > 0 && (
                  <ul className="mt-0.5 mb-1 ml-3.5 border-l pl-1.5">
                    {sessions.map((session) => {
                      const title = session.title ?? t('side.session.new')
                      return (
                        <li key={session.id} className={cn(row, session.id === selected && 'bg-accent')}>
                          <SessionLink session={session} selected={session.id === selected} onSelect={() => on.onSelect(session.id)} />
                          {!archived && (
                            <RowTools>
                              <RowButton label={t('side.restore.of', { name: title })} hint={t('side.restore')} icon="unarchive" onClick={() => on.onRestoreSession(session.id)} />
                              <RowButton label={t('side.session.close.of', { title })} hint={t('side.session.close')} icon="close" onClick={() => on.onClose(session)} />
                            </RowTools>
                          )}
                        </li>
                      )
                    })}
                  </ul>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </li>
  )
}

function Folder({ name }: { name: string }) {
  return (
    <span className="flex min-w-0 flex-1 items-center gap-1.5">
      <Icon name="folder" className="text-[1.125rem]!" />
      <span className="truncate">{name}</span>
    </span>
  )
}
