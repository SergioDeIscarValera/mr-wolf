import { Icon } from '@/components/Icon'
import { NewSession } from '@/components/NewSession'
import type { ProjectActions } from '@/components/ProjectList'
import { Spinner } from '@/components/Spinner'
import type { Options, Project, SessionInfo } from '@/contracts.gen'
import { modelName } from '@/lib/options'
import { cn } from '@/lib/utils'

interface Props extends ProjectActions {
  /** On a narrow screen it is a drawer: whether it is out. A wide one always shows it. */
  open: boolean
  projects: Project[]
  sessions: SessionInfo[]
  options?: Options
  selected?: string
  onSelect: (id: string) => void
  onOpen: (project: string) => void
  onClose: (id: string) => void
}

const heading = 'px-4 pt-4 pb-1.5 text-xs font-medium text-muted-foreground'

export function Sidebar({
  open,
  projects,
  sessions,
  options,
  selected,
  onSelect,
  onOpen,
  onClose,
  ...actions
}: Props) {
  return (
    <nav
      aria-label="Sessions and projects"
      className={cn(
        'absolute inset-y-0 left-0 z-40 flex w-[min(20rem,86vw)] shrink-0 flex-col border-r bg-card transition-transform duration-200 md:static md:w-68 md:translate-x-0',
        !open && '-translate-x-full',
      )}
    >
      <h2 className={heading}>Sessions</h2>
      <ul className="max-h-[40%] shrink-0 overflow-y-auto px-2">
        {sessions.length === 0 && (
          <li className="px-2 py-1.5 text-xs text-muted-foreground">None open yet.</li>
        )}
        {sessions.map((session) => (
          <li
            key={session.id}
            className={cn(
              'group flex items-center rounded-md hover:bg-accent focus-within:bg-accent',
              session.id === selected && 'bg-accent',
            )}
          >
            <button
              aria-current={session.id === selected}
              className="flex min-w-0 flex-1 items-center gap-2 px-2 py-1.5 text-left outline-none pointer-coarse:py-2.5"
              onClick={() => onSelect(session.id)}
            >
              <span className="grid size-4 shrink-0 place-items-center">
                {session.state === 'busy' ? (
                  <Spinner className="size-3.5" />
                ) : (
                  <span className="size-1.5 rounded-full bg-muted-foreground/60" />
                )}
              </span>
              <span className="truncate">{session.project}</span>
              <span className="ml-auto shrink-0 text-xs text-muted-foreground group-hover:hidden group-focus-within:hidden pointer-coarse:hidden">
                {modelName(options, session.model)}
              </span>
            </button>
            <button
              aria-label={`Close ${session.project}`}
              className="mr-1 hidden size-6 place-items-center rounded-md text-muted-foreground outline-none group-hover:grid group-focus-within:grid pointer-coarse:grid pointer-coarse:size-9 hover:bg-background hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
              onClick={() => onClose(session.id)}
            >
              <Icon name="close" className="text-[1rem]!" />
            </button>
          </li>
        ))}
      </ul>

      <h2 className={heading}>Projects</h2>
      <NewSession projects={projects} onOpen={onOpen} {...actions} />
    </nav>
  )
}
