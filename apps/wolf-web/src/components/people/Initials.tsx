import type { Person } from '@/contracts.gen'
import { nameOf } from '@/hooks/usePeople'
import { cn } from '@/lib/utils'

const initials = (name: string) =>
  name
    .split(/[\s.@_-]+/)
    .slice(0, 2)
    .map(([first = '']) => first.toUpperCase())
    .join('')

/** A person in a small round mark. `label` says why they are there. */
export function Initials({ person, label, className }: { person: Person; label?: string; className?: string }) {
  return (
    <span
      title={label}
      className={cn(
        'grid size-5 shrink-0 place-items-center rounded-full bg-secondary text-[0.5625rem] font-semibold text-muted-foreground select-none',
        className,
      )}
    >
      <span aria-hidden>{initials(nameOf(person))}</span>
      {label && <span className="sr-only">{label}</span>}
    </span>
  )
}
