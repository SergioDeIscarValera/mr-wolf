import type { WindowLimit } from '@/contracts.gen'
import { t } from '@/lib/i18n'
import { percent } from '@/lib/numbers'
import { allowed, type Stretch } from '@/lib/settings/pace'
import { cn } from '@/lib/utils'

interface Props {
  window: WindowLimit
  /** When the window began and when it ends, while one is under way. */
  stretch?: Stretch
  /** How much of the window has gone by, and how much of the account is spent. */
  gone?: number
  used?: number
  over: boolean
}

const when = new Intl.DateTimeFormat(undefined, { weekday: 'short', hour: '2-digit', minute: '2-digit' })
const down = (share: number) => (1 - share) * 100
// Near the end of the window, what is said of now goes before it: there is no room after.
const LATE = 0.7

/** What the sessions may spend from one reset to the next, what is spent, and what is kept from them. */
export function Pace({ window, stretch, gone, used, over }: Props) {
  const { limit, head_start } = window
  const whole = 1 - (head_start ?? 1)
  const line = `M0,${down(allowed(window, 0))}L${whole * 100},${down(limit)}L100,${down(limit)}`
  const spent = over ? 'bg-destructive' : 'bg-foreground'
  return (
    <figure className="min-w-0 space-y-3">
      <dl className="grid grid-cols-3 gap-3">
        <Share name={t('settings.limit.spent')} value={used} mark={cn('rounded-[2px]', spent)} />
        <Share name={t('settings.limit.allowed')} value={allowed(window, gone ?? 1)} mark="rounded-[2px] border-t-2 border-primary bg-primary/25" />
        <Share name={t('settings.limit.kept')} value={1 - limit} mark="rounded-[2px] bg-foreground/15" />
      </dl>
      <div aria-hidden>
        <div className="relative h-32 overflow-hidden rounded-lg border bg-background">
          <div className="absolute inset-x-0 top-0 bg-foreground/8" style={{ height: `${down(limit)}%` }} />
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 size-full">
            <path d={`${line}V100H0Z`} className="fill-primary/20" />
            <path d={line} vectorEffect="non-scaling-stroke" className="fill-none stroke-primary stroke-2" />
          </svg>
          {gone !== undefined && (
            <div className="absolute inset-y-0 w-px bg-foreground/40" style={{ left: `${gone * 100}%` }}>
              <span className={cn('absolute top-1 text-[0.7rem]', gone > LATE ? 'right-1.5' : 'left-1.5')}>{t('settings.limit.now')}</span>
              {used !== undefined && (
                <span
                  className={cn('absolute bottom-0 w-2.5 -translate-x-1/2 rounded-t ring-2 ring-background', spent)}
                  style={{ height: `${Math.min(used, 1) * 100}%` }}
                />
              )}
            </div>
          )}
        </div>
        <p className="mt-1 flex justify-between text-[0.7rem] text-muted-foreground">
          <span>{stretch ? when.format(stretch.from * 1000) : t('settings.limit.start')}</span>
          <span>{stretch ? when.format(stretch.to * 1000) : t('settings.limit.end')}</span>
        </p>
      </div>
    </figure>
  )
}

/** One of the three parts of the account, beside the mark it has in the drawing. */
function Share({ name, value, mark }: { name: string; value?: number; mark: string }) {
  return (
    <div className="flex flex-col-reverse justify-end">
      <dt className="flex items-start gap-1.5 text-xs text-muted-foreground">
        <span aria-hidden className={cn('mt-1 size-2.5 shrink-0', mark)} />
        {name}
      </dt>
      <dd className="text-xl font-semibold tabular-nums">{value === undefined ? '?' : percent(value)}</dd>
    </div>
  )
}
