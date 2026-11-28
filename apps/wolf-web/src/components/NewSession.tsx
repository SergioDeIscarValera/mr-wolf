import { useState } from 'react'
import { Icon } from '@/components/Icon'
import { type ProjectActions, ProjectList } from '@/components/ProjectList'
import type { Project } from '@/contracts.gen'

interface Props extends ProjectActions {
  projects: Project[]
  onOpen: (project: string) => void
}

/** The projects, to find one and open a session in it. */
export function NewSession({ projects, onOpen, ...actions }: Props) {
  const { onCreate, onRename, onDelete } = actions
  const [filter, setFilter] = useState('')

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      <label className="mx-2 flex h-7 items-center gap-1.5 rounded-lg border border-input px-2 focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/50 dark:bg-input/30">
        <Icon name="search" className="text-[1rem]! text-muted-foreground" />
        <input
          aria-label="Find a project"
          placeholder="Find a project"
          className="min-w-0 flex-1 bg-transparent text-xs outline-none placeholder:text-muted-foreground"
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
        />
      </label>

      <ProjectList
        projects={projects}
        filter={filter}
        onOpen={onOpen}
        onCreate={onCreate}
        onRename={onRename}
        onDelete={onDelete}
      />
    </div>
  )
}
