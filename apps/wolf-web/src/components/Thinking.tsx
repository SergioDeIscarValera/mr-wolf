import { useState } from 'react'
import { Icon } from '@/components/Icon'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import type { Effort, Options, SessionChange } from '@/contracts.gen'
import { effortName, modelName } from '@/lib/options'
import { cn } from '@/lib/utils'
import { said, t } from '@/lib/i18n'

interface Props {
  /** The session or the job it sets: each remembers on its own how it is shown. */
  of: string
  options?: Options
  model?: string | null
  effort?: Effort | null
  /** A turn is running: what it runs on cannot change under it. */
  disabled: boolean
  onChange: (change: SessionChange) => void
}

const KEY = 'wolf.thinking'
// Narrow, a name is cut with an ellipsis and the arrow goes: the bar keeps to one row.
const trigger =
  'h-8! min-w-0 gap-1 border-transparent bg-transparent! px-2 text-xs hover:bg-accent! *:data-[slot=select-value]:block *:data-[slot=select-value]:truncate max-sm:px-1.5 max-sm:*:last:hidden'

function remembered(of: string): boolean {
  try {
    return localStorage.getItem(`${KEY}.${of}`) === 'detail'
  } catch {
    return false
  }
}

/**
 * How hard the session thinks from its next turn: a level by name, or, for whoever wants to
 * choose them, the model and the effort behind it.
 */
export function Thinking({ of, options, model, effort, disabled, onChange }: Props) {
  const [detail, setDetail] = useState(() => remembered(of))
  const levels = options?.levels ?? []
  const models = options?.models ?? []
  const efforts = models.find(({ id }) => id === model)?.efforts ?? []
  const show = (next: boolean) => {
    setDetail(next)
    localStorage.setItem(`${KEY}.${of}`, next ? 'detail' : 'simple')
  }

  return (
    <div className="flex min-w-0 items-center gap-1" title={disabled ? t('thinking.later') : undefined}>
      {/* First, so it stays put when what follows it changes width. */}
      {levels.length > 0 && (
        <button
          type="button"
          aria-pressed={detail}
          aria-label={t('thinking.detail')}
          title={t(detail ? 'thinking.simple' : 'thinking.detail')}
          className={cn(
            'grid size-8 shrink-0 place-items-center rounded-lg text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring',
            detail && 'text-foreground',
          )}
          onClick={() => show(!detail)}
        >
          <Icon name="tune" className="text-[1.125rem]!" />
        </button>
      )}
      {detail || levels.length === 0 ? (
        <>
          <Select value={model ?? ''} disabled={disabled} onValueChange={(id) => onChange({ model: id })}>
            <SelectTrigger aria-label={t('thinking.model')} className={trigger}>
              <SelectValue placeholder={t('thinking.model')} />
            </SelectTrigger>
            <SelectContent position="popper" align="start" side="top">
              {models.map(({ id, name }) => (
                <SelectItem key={id} value={id}>
                  {name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Select
            value={effort ?? ''}
            disabled={disabled || efforts.length === 0}
            onValueChange={(level) => onChange({ effort: level as Effort })}
          >
            <SelectTrigger aria-label={t('thinking.effort')} className={cn(trigger, 'shrink-0')}>
              <SelectValue placeholder={t('thinking.effort')} />
            </SelectTrigger>
            <SelectContent position="popper" align="start" side="top">
              {efforts.map((level) => (
                <SelectItem key={level} value={level}>
                  {effortName(level)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </>
      ) : (
        <div role="radiogroup" aria-label={t('thinking.label')} className="flex h-8 shrink-0 rounded-lg bg-muted/60 p-0.5">
          {levels.map((level) => {
            const taken = level.model === model && level.effort === effort
            return (
              <button
                key={level.name}
                type="button"
                role="radio"
                aria-checked={taken}
                disabled={disabled}
                title={t('thinking.level', {
                  model: modelName(options, level.model) ?? level.model,
                  effort: effortName(level.effort).toLowerCase(),
                })}
                className={cn(
                  'rounded-md px-2.5 text-xs text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-60',
                  taken && 'bg-background text-foreground shadow-sm',
                )}
                onClick={() => onChange({ model: level.model, effort: level.effort })}
              >
                {said(`level.${level.name}`) ?? level.name}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
