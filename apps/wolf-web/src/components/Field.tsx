import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

interface Props extends ComponentProps<'input'> {
  label: string
  /** What is asked of the answer, under it. */
  hint?: string
}

/** One thing a form asks for, under its label. */
export function Field({ label, hint, className, ...input }: Props) {
  return (
    <label className={cn('flex min-w-0 flex-col gap-1.5 text-xs text-muted-foreground', className)}>
      {label}
      <input
        className="h-9 w-full rounded-lg border border-input bg-card px-3 text-base text-foreground outline-none focus:border-ring/60 read-only:text-muted-foreground aria-invalid:border-destructive md:text-sm"
        {...input}
      />
      {hint && <span>{hint}</span>}
    </label>
  )
}
