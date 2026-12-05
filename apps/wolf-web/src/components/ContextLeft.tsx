import { t } from '@/lib/i18n'
import type { Gauge } from '@/lib/transcript'
import { cn } from '@/lib/utils'

const RADIUS = 6
const AROUND = 2 * Math.PI * RADIUS

/** How much of a context is left before it is compacted: a ring that empties, and its share. */
export function ContextLeft({ gauge, className }: { gauge: Gauge; className?: string }) {
  const left = Math.max(0, Math.min(100, Math.round(100 - (gauge.used * 100) / gauge.limit)))
  const label = t('context.left', { left })
  return (
    <span
      role="meter"
      aria-label={label}
      aria-valuenow={left}
      aria-valuemin={0}
      aria-valuemax={100}
      title={label}
      className={cn(
        'flex shrink-0 items-center gap-1 text-xs tabular-nums',
        left <= 10 ? 'text-destructive' : left <= 25 ? 'text-warning' : 'text-muted-foreground',
        className,
      )}
    >
      <svg viewBox="0 0 16 16" aria-hidden className="size-3.5 -rotate-90">
        <circle cx="8" cy="8" r={RADIUS} fill="none" stroke="currentColor" strokeWidth="2" opacity="0.25" />
        <circle
          cx="8"
          cy="8"
          r={RADIUS}
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeDasharray={AROUND}
          strokeDashoffset={AROUND * (1 - left / 100)}
        />
      </svg>
      {left}%
    </span>
  )
}
