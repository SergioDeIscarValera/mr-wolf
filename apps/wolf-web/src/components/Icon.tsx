import { cn } from '@/lib/utils'

/**
 * A Material Symbol by its name: https://fonts.google.com/icons
 * It is a square the size of its font, so it centres, spins and aligns like any box.
 */
export function Icon({ name, className }: { name: string; className?: string }) {
  return (
    <span
      aria-hidden
      className={cn(
        'material-symbols-outlined inline-flex size-[1em] shrink-0 items-center justify-center text-[1.25rem]! leading-none select-none',
        className,
      )}
    >
      {name}
    </span>
  )
}
