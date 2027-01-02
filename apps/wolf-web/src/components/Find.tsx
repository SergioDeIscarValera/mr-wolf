import { Icon } from '@/components/Icon'
import { cn } from '@/lib/utils'

interface Props {
  label: string
  value: string
  onChange: (value: string) => void
  className?: string
}

/** Where a list is cut to what is looked for. */
export function Find({ label, value, onChange, className }: Props) {
  return (
    <label className={cn('flex h-8 items-center gap-1.5 rounded-lg border border-input px-2 focus-within:border-ring/60 dark:bg-input/30', className)}>
      <Icon name="search" className="text-[1rem]! text-muted-foreground" />
      <input
        aria-label={label}
        placeholder={label}
        className="min-w-0 flex-1 bg-transparent text-base outline-none placeholder:text-muted-foreground md:text-xs"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  )
}
