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
      <path
        className="fill-primary"
        d="M8 1.6 12.7 7.4 16 6.5l3.3.9L24 1.6l1.5 7.6 2.9 4.3-3.6 1.2 1.1 2.9-4.2.2-2.5 4.6L16 24l-3.2-1.6-2.5-4.6-4.2-.2 1.1-2.9-3.6-1.2 2.9-4.3z"
      />
      <path
        className="fill-background"
        d="M9.9 11.2 14.5 13.3l-1 1.3-3.1-1.2zM22.1 11.2 17.5 13.3l1 1.3 3.1-1.2zM14.3 20.6h3.4L16 22.7z"
      />
      {tie && (
        <path
          className="fill-blood"
          d="M9.2 25.4 15 27.2v1.8l-5.8 1.8zM22.8 25.4 17 27.2v1.8l5.8 1.8zM15.2 26.6h1.6a.6.6 0 0 1 .6.6v1.8a.6.6 0 0 1-.6.6h-1.6a.6.6 0 0 1-.6-.6v-1.8a.6.6 0 0 1 .6-.6z"
        />
      )}
    </svg>
  )
}

/** The name, set like the title of the film: heavy yellow letters over a red shadow. */
export function Wordmark({ className }: { className?: string }) {
  return <span className={cn('title-card', className)}>Mr. Wolf</span>
}
