import { WOLF } from '@/lib/logo'
import { cn } from '@/lib/utils'

/**
 * Mr. Wolf: a wolf, front on. Drawn large it wears the bow tie he takes to a job at eight in
 * the morning; small, the tie is a smudge, so the head stands alone and fills the box.
 */
export function Logo({ tie = false, className }: { tie?: boolean; className?: string }) {
  return (
    <svg
      viewBox={tie ? '0 0 32 32' : '1.4 0 29.2 25.6'}
      aria-hidden
      className={cn('size-6 shrink-0', className)}
    >
      <path className="fill-primary" d={WOLF.head} />
      <path className="fill-background" d={WOLF.face} />
      {tie && <path className="fill-blood" d={WOLF.tie} />}
    </svg>
  )
}

/** The name, set like the title of the film: heavy yellow letters over a red shadow. */
export function Wordmark({ className }: { className?: string }) {
  return <span className={cn('title-card', className)}>Mr. Wolf</span>
}
