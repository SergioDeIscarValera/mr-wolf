import { useState } from 'react'
import { type Asking, Confirm } from '@/components/Confirm'
import { Icon } from '@/components/Icon'
import { Name, ProjectGroup } from '@/components/ProjectGroup'
import type { Project, SessionInfo } from '@/contracts.gen'
import { cn } from '@/lib/utils'

interface Props {
  /** On a narrow screen it is a drawer: whether it is out. A wide one always shows it. */
  open: boolean
  projects: Project[]
  /** Every open session, the last one touched first. */
  sessions: SessionInfo[]
  selected?: string
  onSelect: (id: string) => void
  onOpen: (project: string) => void
  onClose: (id: string) => void
  onCreate: (name: string) => void
  onRename: (name: string, next: string) => void
  onDelete: (name: string) => void
}

/** The projects, each with the sessions working in it: where a job is found or started. */
export function Sidebar({ open, projects, sessions, selected, onSelect, onOpen, onClose, ...on }: Props) {
  const [filter, setFilter] = useState('')
  const [making, setMaking] = useState(false)
  // A project shows its sessions unless it was folded, and hides an empty list unless unfolded.
  const [toggled, setToggled] = useState<Record<string, boolean>>({})
  const [asking, setAsking] = useState<Asking>()

  const wanted = filter.trim().toLowerCase()
  const groups = projects
    .map(({ name }) => ({ name, sessions: sessions.filter(({ project }) => project === name) }))
    .filter(
      ({ name, sessions }) =>
        name.toLowerCase().includes(wanted) ||
        sessions.some(({ title }) => title?.toLowerCase().includes(wanted)),
    )
    // The projects somebody is working in first, by their newest session; the rest by name.
    .sort((one, other) => (other.sessions[0]?.active_at ?? 0) - (one.sessions[0]?.active_at ?? 0))

  return (
    <nav
      aria-label="Projects and sessions"
      className={cn(
        'absolute inset-y-0 left-0 z-40 flex w-[min(20rem,86vw)] shrink-0 flex-col gap-2 border-r bg-card pt-3 transition-transform duration-200 md:static md:w-72 md:translate-x-0',
        !open && '-translate-x-full',
      )}
    >
      <label className="mx-2 flex h-8 items-center gap-1.5 rounded-lg border border-input px-2 focus-within:border-ring/60 dark:bg-input/30">
        <Icon name="search" className="text-[1rem]! text-muted-foreground" />
        <input
          aria-label="Find a project or a session"
          placeholder="Find a project or a session"
          className="min-w-0 flex-1 bg-transparent text-base outline-none placeholder:text-muted-foreground md:text-xs"
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
        />
      </label>

      <ul className="min-h-0 flex-1 overflow-y-auto px-2 pb-2">
        <li className="flex items-center rounded-md hover:bg-accent focus-within:bg-accent">
          {making ? (
            <Name
              label="Name of the new project"
              onDone={() => setMaking(false)}
              onName={(name) => {
                on.onCreate(name)
                setMaking(false)
              }}
            />
          ) : (
            <button
              className="flex min-w-0 flex-1 items-center gap-2 px-2 py-1.5 text-left text-primary outline-none pointer-coarse:py-2.5"
              onClick={() => setMaking(true)}
            >
              <Icon name="add" className="text-[1.125rem]!" />
              New project
            </button>
          )}
        </li>
        {groups.map(({ name, sessions }) => (
          <ProjectGroup
            key={name}
            name={name}
            sessions={sessions}
            open={wanted ? true : (toggled[name] ?? sessions.length > 0)}
            selected={selected}
            onToggle={() => setToggled((held) => ({ ...held, [name]: !(held[name] ?? sessions.length > 0) }))}
            onSelect={onSelect}
            onOpen={() => {
              setToggled((held) => ({ ...held, [name]: true }))
              onOpen(name)
            }}
            onClose={(session) =>
              setAsking({
                title: 'Close this session?',
                body: `“${session.title ?? 'New session'}” in ${name} is closed and its conversation is erased. What it changed in the project stays.`,
                action: 'Close it',
                onConfirm: () => onClose(session.id),
              })
            }
            onRename={(next) => on.onRename(name, next)}
            onDelete={() =>
              setAsking({
                title: `Move ${name} to the bin?`,
                body: 'It leaves the list. Its files are kept in .trash under the projects folder, where a shell can bring them back.',
                action: 'Bin it',
                onConfirm: () => on.onDelete(name),
              })
            }
          />
        ))}
        {groups.length === 0 && (
          <li className="px-2 py-1.5 text-xs text-muted-foreground">
            {projects.length === 0 ? 'No projects yet.' : `Nothing matches “${filter.trim()}”.`}
          </li>
        )}
      </ul>
      <Confirm asking={asking} onDone={() => setAsking(undefined)} />
    </nav>
  )
}
