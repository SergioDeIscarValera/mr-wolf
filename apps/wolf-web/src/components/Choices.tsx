import { cn } from '@/lib/utils'

interface Props<T extends string> {
  label: string
  options: readonly T[]
  /** Nothing, while it stands on none of them. */
  chosen?: T
  says: (option: T) => string
  className?: string
  onChoose: (option: T) => void
}

/** A few options side by side, one of them taken. */
export function Choices<T extends string>({ label, options, chosen, says, className, onChoose }: Props<T>) {
  return (
    <div role="radiogroup" aria-label={label} className={cn('flex rounded-lg border bg-card p-0.5', className)}>
      {options.map((option) => (
        <button
          key={option}
          role="radio"
          aria-checked={option === chosen}
          className={cn(
            'rounded-md px-2.5 py-1 text-xs outline-none focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:py-2',
            option === chosen ? 'bg-primary font-medium text-primary-foreground' : 'text-muted-foreground hover:text-foreground',
          )}
          onClick={() => onChoose(option)}
        >
          {says(option)}
        </button>
      ))}
    </div>
  )
}
