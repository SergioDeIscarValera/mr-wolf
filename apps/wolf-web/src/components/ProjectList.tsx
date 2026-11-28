import { type KeyboardEvent, useState } from 'react'
import { Icon } from '@/components/Icon'
import type { Project } from '@/contracts.gen'

export interface ProjectActions {
  onCreate: (name: string) => void
  onRename: (name: string, next: string) => void
  onDelete: (name: string) => void
}

interface Props extends ProjectActions {
  projects: Project[]
  /** What the person typed to find a project. */
  filter: string
  onOpen: (name: string) => void
}

const small =
  'grid size-6 shrink-0 place-items-center rounded-md text-muted-foreground outline-none hover:bg-background hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:size-9'

/** The projects: open a session in one, make a new one, rename or bin one. */
export function ProjectList({ projects, filter, onOpen, onCreate, onRename, onDelete }: Props) {
  const [changing, setChanging] = useState<{ name: string; how: 'rename' | 'delete' }>()
  const [making, setMaking] = useState(false)
  const wanted = filter.trim().toLowerCase()
  const shown = projects.filter(({ name }) => name.toLowerCase().includes(wanted))
  const done = () => setChanging(undefined)

  return (
    <ul className="min-h-0 flex-1 overflow-y-auto px-2 pb-2">
      <li className="flex items-center rounded-md hover:bg-accent focus-within:bg-accent">
        {making ? (
          <Name
            label="Name of the new project"
            onDone={() => setMaking(false)}
            onName={(name) => {
              onCreate(name)
              setMaking(false)
            }}
          />
        ) : (
          <button
            className="flex min-w-0 flex-1 items-center gap-2 px-2 py-1.5 text-left text-primary outline-none"
            onClick={() => setMaking(true)}
          >
            <Icon name="add" className="text-[1.125rem]!" />
            New project
          </button>
        )}
      </li>
      {shown.map(({ name }) => (
        <li
          key={name}
          className="group flex items-center rounded-md hover:bg-accent focus-within:bg-accent"
        >
          {changing?.name === name && changing.how === 'rename' ? (
            <Name
              label={`New name for ${name}`}
              held={name}
              onDone={done}
              onName={(next) => {
                if (next !== name) onRename(name, next)
                done()
              }}
            />
          ) : changing?.name === name ? (
            <p className="flex min-w-0 flex-1 items-center gap-2 px-2 py-1 text-xs">
              <span className="min-w-0 flex-1 truncate">
                Bin <span className="font-medium">{name}</span>?
              </span>
              <button
                className="rounded-md px-2 py-1 font-medium text-destructive outline-none hover:bg-destructive/10 focus-visible:ring-2 focus-visible:ring-ring"
                onClick={() => {
                  onDelete(name)
                  done()
                }}
              >
                Bin it
              </button>
              <button
                autoFocus
                className="rounded-md px-2 py-1 outline-none hover:bg-background focus-visible:ring-2 focus-visible:ring-ring"
                onClick={done}
              >
                Keep
              </button>
            </p>
          ) : (
            <>
              <button
                className="flex min-w-0 flex-1 items-center gap-2 px-2 py-1.5 text-left outline-none pointer-coarse:py-2.5"
                title={`Open a session in ${name}`}
                onClick={() => onOpen(name)}
              >
                <Icon name="folder" className="text-[1.125rem]! text-muted-foreground" />
                <span className="truncate">{name}</span>
              </button>
              <span className="mr-1 hidden gap-0.5 group-hover:flex group-focus-within:flex pointer-coarse:flex">
                <button
                  aria-label={`Rename ${name}`}
                  title="Rename"
                  className={small}
                  onClick={() => setChanging({ name, how: 'rename' })}
                >
                  <Icon name="edit" className="text-[1rem]!" />
                </button>
                <button
                  aria-label={`Bin ${name}`}
                  title="Move to the bin"
                  className={small}
                  onClick={() => setChanging({ name, how: 'delete' })}
                >
                  <Icon name="delete" className="text-[1rem]!" />
                </button>
              </span>
            </>
          )}
        </li>
      ))}
      {shown.length === 0 && (
        <li className="px-2 py-1.5 text-xs text-muted-foreground">
          {projects.length === 0 ? 'No projects yet.' : `Nothing matches “${filter.trim()}”.`}
        </li>
      )}
    </ul>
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
function Name({ label, held = '', onName, onDone }: NameProps) {
  const [name, setName] = useState(held)
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Enter' && name.trim()) onName(name.trim())
    if (event.key === 'Escape') onDone()
  }
  return (
    <input
      autoFocus
      aria-label={label}
      placeholder="Name, then Enter"
      className="mx-1 my-0.5 h-7 min-w-0 flex-1 rounded-md border border-ring/60 bg-background px-2 text-sm outline-none placeholder:text-muted-foreground"
      value={name}
      onChange={(event) => setName(event.target.value)}
      onKeyDown={onKeyDown}
      onBlur={onDone}
      onFocus={(event) => event.target.select()}
    />
  )
}
