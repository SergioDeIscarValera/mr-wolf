import { cn } from '@/lib/utils'

/** A Material Symbol by its name: https://fonts.google.com/icons */
export function Icon({ name, className }: { name: string; className?: string }) {
  return (
    <span aria-hidden className={cn('material-symbols-outlined text-[1.25em]! leading-none', className)}>
      {name}
    </span>
  )
}
