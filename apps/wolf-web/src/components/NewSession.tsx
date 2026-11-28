import { useState } from 'react'
import { Icon } from '@/components/Icon'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import type { Effort, Options, Project } from '@/contracts.gen'
import { useChoice } from '@/hooks/useChoice'
import { effortName } from '@/lib/options'

interface Props {
  projects: Project[]
  options?: Options
  onOpen: (project: string, model?: string, effort?: Effort) => void
}

const trigger = 'h-7! w-full min-w-0 text-xs'

/** Pick how the next session runs, then the project it runs in. */
export function NewSession({ projects, options, onOpen }: Props) {
  const { models, model, efforts, effort, choose } = useChoice(options)
  const [filter, setFilter] = useState('')
  const shown = projects.filter(({ name }) => name.toLowerCase().includes(filter.toLowerCase()))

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
          aria-label="Find a project"
          placeholder="Find a project"
          className="min-w-0 flex-1 bg-transparent text-xs outline-none placeholder:text-muted-foreground"
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
        />
      </label>

      <ul className="min-h-0 flex-1 overflow-y-auto px-2 pb-2">
        {shown.map(({ name }) => (
          <li key={name}>
            <button
              className="group flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left outline-none hover:bg-accent focus-visible:bg-accent"
              onClick={() => onOpen(name, model?.id, effort)}
            >
              <Icon name="folder" className="text-[1.125rem]! text-muted-foreground" />
              <span className="truncate">{name}</span>
              <Icon
                name="add"
                className="ml-auto text-[1.125rem]! text-muted-foreground opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100"
              />
            </button>
          </li>
        ))}
        {shown.length === 0 && (
          <li className="px-2 py-1.5 text-xs text-muted-foreground">
            {projects.length === 0 ? 'No projects under the root.' : `Nothing matches “${filter}”.`}
          </li>
        )}
      </ul>
    </div>
  )
}
