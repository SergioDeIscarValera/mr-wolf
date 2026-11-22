import { Icon } from '@/components/Icon'
import { Button } from '@/components/ui/button'
import type { Project, SessionInfo } from '@/contracts.gen'
import { cn } from '@/lib/utils'

interface Props {
  projects: Project[]
  sessions: SessionInfo[]
  selected?: string
  onSelect: (id: string) => void
  onOpen: (project: string) => void
  onClose: (id: string) => void
}

const heading = 'px-2 pt-3 pb-1 text-xs font-medium text-muted-foreground'

export function Sidebar({ projects, sessions, selected, onSelect, onOpen, onClose }: Props) {
  return (
    <nav className="flex w-64 shrink-0 flex-col overflow-y-auto border-r bg-card p-2">
      <h2 className={heading}>Sessions</h2>
      {sessions.length === 0 && <p className="px-2 text-xs text-muted-foreground">None open.</p>}
      {sessions.map((session) => (
        <div
          key={session.id}
          className={cn(
            'group flex items-center rounded-md hover:bg-accent',
            session.id === selected && 'bg-accent',
          )}
        >
          <button
            className="flex min-w-0 flex-1 items-center gap-2 px-2 py-1.5 text-left"
            onClick={() => onSelect(session.id)}
          >
            <Icon
              name={session.state === 'busy' ? 'progress_activity' : 'chat_bubble'}
              className={session.state === 'busy' ? 'animate-spin text-primary' : 'text-muted-foreground'}
            />
            <span className="truncate">{session.project}</span>
          </button>
          <Button
            size="icon-xs"
            variant="ghost"
            aria-label={`Close ${session.project}`}
            className="mr-1 opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
            onClick={() => onClose(session.id)}
          >
            <Icon name="close" />
          </Button>
        </div>
      ))}

      <h2 className={heading}>Projects</h2>
      {projects.map((project) => (
        <button
          key={project.name}
          className="flex items-center gap-2 rounded-md px-2 py-1.5 text-left hover:bg-accent"
          onClick={() => onOpen(project.name)}
        >
          <Icon name="add" className="text-muted-foreground" />
          <span className="truncate">{project.name}</span>
        </button>
      ))}
    </nav>
  )
}
