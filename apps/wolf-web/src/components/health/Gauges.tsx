import type { ReactNode } from 'react'
import { smooth } from '@/lib/analytics/geometry'
import { type Level, TONES } from '@/lib/health/format'
import { cn } from '@/lib/utils'


/** A bar filled to `value` of the whole, with a tick at `mark` when it has one. It slides rather than grows: a
 * transform moves on the compositor, where a width would lay the page out again each frame. */
export function Meter({ value, tone = 'calm', mark, label, className }: { value: number; tone?: Level; mark?: number; label: string; className?: string }) {
  const filled = Math.min(Math.max(value, 0), 1)
  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(filled * 100)}
      className={cn('relative h-2 overflow-hidden rounded-full bg-muted', className)}
    >
      <div className={cn('size-full rounded-full transition-transform duration-500 ease-notched', TONES[tone].fill)} style={{ transform: `translateX(${(filled - 1) * 100}%)` }} />
      {mark !== undefined && <div className="absolute inset-y-0 w-0.5 bg-foreground/70" style={{ left: `${mark * 100}%` }} />}
    </div>
  )
}

const WIDTH = 120
const HEIGHT = 32

/** The line of the last minute of a measure, the newest at the right, against `top` or its own peak. */
export function Spark({ values, slots, top, colour }: { values: number[]; slots: number; top?: number; colour: string }) {
  const peak = top ?? Math.max(...values, 1e-9)
  const step = WIDTH / Math.max(slots - 1, 1)
  const start = WIDTH - step * (values.length - 1)
  const points = values.map((value, index): [number, number] => [start + index * step, HEIGHT - (Math.min(value / peak, 1) * (HEIGHT - 2) + 1)])
  const line = smooth(points)
  return (
    <svg aria-hidden viewBox={`0 0 ${WIDTH} ${HEIGHT}`} preserveAspectRatio="none" className="h-8 w-full overflow-visible">
      {points.length > 1 && (
        <>
          <path d={`${line}L${WIDTH},${HEIGHT}L${start},${HEIGHT}Z`} fill={colour} opacity={0.15} />
          <path d={line} fill="none" stroke={colour} strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
        </>
      )}
    </svg>
  )
}

/** A titled card of the board. */
export function Section({ title, aside, className, children }: { title: string; aside?: ReactNode; className?: string; children: ReactNode }) {
  return (
    <section aria-label={title} className={cn('min-w-0 rounded-xl border bg-card p-4 contain-content sm:p-5', className)}>
      <header className="mb-3 flex items-baseline justify-between gap-3">
        <h3 className="title-card text-lg">{title}</h3>
        {aside && <div className="text-xs text-muted-foreground">{aside}</div>}
      </header>
      {children}
    </section>
  )
}
