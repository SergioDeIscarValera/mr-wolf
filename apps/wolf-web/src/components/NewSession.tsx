import { useState } from 'react'
import { Icon } from '@/components/Icon'
import { type ProjectActions, ProjectList } from '@/components/ProjectList'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import type { Effort, Options, Project } from '@/contracts.gen'
import { useChoice } from '@/hooks/useChoice'
import { effortName } from '@/lib/options'

interface Props extends ProjectActions {
  projects: Project[]
  options?: Options
  onOpen: (project: string, model?: string, effort?: Effort) => void
}

const trigger = 'h-7! w-full min-w-0 text-xs'

/** Pick how the next session runs, then the project it runs in. */
export function NewSession({ projects, options, onOpen, ...actions }: Props) {
  const { onCreate, onRename, onDelete } = actions
  const { models, model, efforts, effort, choose } = useChoice(options)
  const [filter, setFilter] = useState('')

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      <div className="grid grid-cols-[3fr_2fr] gap-1.5 px-2">
        <Select value={model?.id ?? ''} onValueChange={(id) => choose({ model: id })}>
          <SelectTrigger aria-label="Model" className={trigger}>
            <SelectValue placeholder="Model" />
          </SelectTrigger>
          <SelectContent position="popper" align="start">
            {models.map(({ id, name }) => (
              <SelectItem key={id} value={id}>
                {name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select
          value={effort ?? ''}
          disabled={efforts.length === 0}
          onValueChange={(level) => choose({ effort: level as Effort })}
        >
          <SelectTrigger aria-label="Effort" className={trigger}>
            <SelectValue placeholder="Effort" />
          </SelectTrigger>
          <SelectContent position="popper" align="start">
            {efforts.map((level) => (
              <SelectItem key={level} value={level}>
                {effortName(level)}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      <label className="mx-2 flex h-7 items-center gap-1.5 rounded-lg border border-input px-2 focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/50 dark:bg-input/30">
        <Icon name="search" className="text-[1rem]! text-muted-foreground" />
        <input
          aria-label="Find or name a project"
          placeholder="Find a project, or name a new one"
          className="min-w-0 flex-1 bg-transparent text-xs outline-none placeholder:text-muted-foreground"
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
        />
      </label>

      <ProjectList
        projects={projects}
        filter={filter}
        onOpen={(name) => onOpen(name, model?.id, effort)}
        onCreate={(name) => {
          onCreate(name)
          setFilter('')
        }}
        onRename={onRename}
        onDelete={onDelete}
      />
    </div>
  )
}
