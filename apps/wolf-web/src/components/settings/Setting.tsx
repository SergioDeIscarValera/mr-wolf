import type { ReactNode } from 'react'
import { Switch } from '@/components/ui/switch'

interface Props {
  title: string
  hint?: ReactNode
  /** What sets it, at the end of the row. */
  control: ReactNode
  children?: ReactNode
}

/** One thing to set, under its name and what it does. */
export function Setting({ title, hint, control, children }: Props) {
  return (
    <div className="space-y-3 border-t py-4 first:border-t-0 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
        <div className="min-w-0 flex-1 basis-60">
          <h4 className="text-sm font-medium">{title}</h4>
          {hint && <p className="mt-0.5 text-xs text-muted-foreground">{hint}</p>}
        </div>
        {control}
      </div>
      {children}
    </div>
  )
}

interface ToggleProps {
  title: string
  hint?: ReactNode
  on: boolean
  disabled?: boolean
  onChange: (on: boolean) => void
  children?: ReactNode
}

export function Toggle({ title, hint, on, disabled, onChange, children }: ToggleProps) {
  return (
    <Setting title={title} hint={hint} control={<Switch aria-label={title} checked={on} disabled={disabled} onCheckedChange={onChange} />}>
      {children}
    </Setting>
  )
}
