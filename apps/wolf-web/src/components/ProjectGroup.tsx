import { type DragEvent, useState } from 'react'
import { Icon } from '@/components/Icon'
import { Name } from '@/components/Name'
import { row } from '@/components/row'
import { RowButton } from '@/components/RowButton'
import { RowTools } from '@/components/RowTools'
import { SessionRow } from '@/components/SessionRow'
import type { Project, SessionInfo } from '@/contracts.gen'
import { nameOf, usePeople } from '@/hooks/usePeople'
import { calls } from '@/lib/attention'
import { cn } from '@/lib/utils'
import { t } from '@/lib/i18n'

interface Props {
  project: Project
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
  /** Left out where a call cannot be held. */
  onCall?: () => void
  onClose: (session: SessionInfo) => void
  onPin: () => void
  onPinSession: (id: string) => void
  onRenameSession: (id: string, title: string) => void
  onArchiveSession: (id: string) => void
  onRename: (next: string) => void
  onArchive: () => void
  onDelete: () => void
  onShare: () => void
  /** Placed by hand: up and down past the next one listed, or onto it by dragging another. */
  move?: { up?: () => void; down?: () => void; onto: (dragged: string) => void }
}

// What a dragged project carries: its name, which no other drag on the page does.
const DRAGGED = 'application/x-wolf-project'

/** A project and, folded under it, the sessions working in it. */
export function ProjectGroup(props: Props) {
  const { project, sessions, open, selected, onToggle, onSelect, onOpen, onCall, onClose } = props
  const { name, owner = '', members = [] } = project
  const { move } = props
  const { me, person } = usePeople()
  const mine = !me || owner === me.id
  const shared = !mine
    ? t('side.project.from', { name: nameOf(person(owner)) })
    : members.length > 0 && t('side.project.with', { names: members.map((member) => nameOf(person(member))).join(', ') })
  const [renaming, setRenaming] = useState(false)
  const [over, setOver] = useState(false)
  const carried = (event: DragEvent) => Boolean(move) && event.dataTransfer.types.includes(DRAGGED)

  return (
    <li>
      <div
        className={cn(row, 'pointer-coarse:min-h-10', over && 'ring-1 ring-primary')}
        draggable={Boolean(move) && !renaming}
        onDragStart={(event) => event.dataTransfer.setData(DRAGGED, name)}
        onDragOver={(event) => {
          if (!carried(event)) return
          event.preventDefault()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(event) => {
          setOver(false)
          const dragged = event.dataTransfer.getData(DRAGGED)
          if (move && dragged && dragged !== name) move.onto(dragged)
        }}
      >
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
              // Under a finger its buttons out take the whole row, until one is used.
              className="flex min-w-0 flex-1 items-center gap-1.5 py-1.5 pr-2 pl-1 text-left outline-none pointer-coarse:py-2.5 pointer-coarse:group-has-data-out:hidden"
              onClick={onToggle}
            >
              <Icon
                name="chevron_right"
                className={cn('text-[1.125rem]! text-muted-foreground transition-transform', open && 'rotate-90')}
              />
              <Icon name="folder" className="text-[1.125rem]! text-muted-foreground" />
              <span className="truncate font-medium">{name}</span>
              {shared && (
                <span title={shared} className="flex">
                  <Icon name="group" className="text-[1rem]! text-muted-foreground" />
                  <span className="sr-only">{shared}</span>
                </span>
              )}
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
            <RowTools
              pin={{ pinned: props.pinned, name, onToggle: props.onPin }}
              more={{
                label: t('side.project.more', { name }),
                tools: (
                  <>
                    {move?.up && <RowButton label={t('side.project.up.of', { name })} hint={t('side.project.up')} icon="arrow_upward" onClick={move.up} />}
                    {move?.down && <RowButton label={t('side.project.down.of', { name })} hint={t('side.project.down')} icon="arrow_downward" onClick={move.down} />}
                    {me && <RowButton label={t('side.project.share.of', { name })} hint={t('side.project.share')} icon="person_add" onClick={props.onShare} />}
                    {mine && (
                      <>
                        <RowButton label={t('side.project.rename.of', { name })} hint={t('side.project.rename')} icon="edit" onClick={() => setRenaming(true)} />
                        <RowButton label={t('side.archive.of', { name })} hint={t('side.archive')} icon="archive" onClick={props.onArchive} />
                        <RowButton label={t('side.project.bin.of', { name })} hint={t('side.project.bin')} icon="delete" onClick={props.onDelete} />
                      </>
                    )}
                  </>
                ),
              }}
            >
              {onCall && <RowButton label={t('call.of', { name })} hint={t('call.start')} icon="call" onClick={onCall} />}
              <RowButton label={t('side.session.new.in', { name })} hint={t('side.session.new')} icon="add" large onClick={onOpen} />
            </RowTools>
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
              onRename={(title) => props.onRenameSession(session.id, title)}
              onArchive={() => props.onArchiveSession(session.id)}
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
