import type { UsageStatus } from '@/contracts.gen'
import { cn } from '@/lib/utils'

const LABELS: Record<string, string> = { five_hour: '5 h', seven_day: 'Week' }
const percent = (share: number) => `${Math.round(share * 100)}%`

/** Each limited window: how much is spent, and the mark it may not pass. */
export function UsageBar({ status }: { status?: UsageStatus }) {
  if (!status) return null
  return (
    <div className="flex items-center gap-5">
      {Object.entries(status.limits).map(([name, limit]) => {
        const used = status.usage?.windows[name]?.used
        const over = used === undefined || used >= limit
        return (
          <div key={name} className="flex items-center gap-2 text-xs" title={`Limit ${percent(limit)}`}>
            <span className="text-muted-foreground">{LABELS[name] ?? name}</span>
            <div className="relative h-1.5 w-24 rounded-full bg-muted">
              <div
                className={cn('h-full rounded-full', over ? 'bg-destructive' : 'bg-primary')}
                style={{ width: percent(Math.min(used ?? 1, 1)) }}
              />
              <div className="absolute -top-0.5 h-2.5 w-px bg-foreground" style={{ left: percent(limit) }} />
            </div>
            <span className={cn('tabular-nums', over && 'text-destructive')}>
              {used === undefined ? '?' : percent(used)}
            </span>
          </div>
        )
      })}
    </div>
  )
}
