import { useState } from 'react'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'
import type { UsageStatus } from '@/contracts.gen'
import { cn } from '@/lib/utils'
import { said, t } from '@/lib/i18n'

const percent = (share: number) => `${Math.round(share * 100)}%`
const when = new Intl.DateTimeFormat(undefined, { weekday: 'short', hour: '2-digit', minute: '2-digit' })

/** Each limited window: how much is spent, and the mark it may not pass. */
export function UsageBar({ status }: { status?: UsageStatus }) {
  if (!status) return null
  return (
    <TooltipProvider delayDuration={200}>
      <div className="flex items-center gap-3 sm:gap-5">
        {Object.keys(status.limits).map((name) => (
          <Limited key={name} name={name} status={status} />
        ))}
      </div>
    </TooltipProvider>
  )
}

function Limited({ name, status }: { name: string; status: UsageStatus }) {
  const [open, setOpen] = useState(false)
  const limit = status.limits[name]
  const window = status.usage?.windows[name]
  const used = window?.used
  const over = used === undefined || used >= limit
  const near = !over && used >= limit * 0.85
  const label = said(`usage.${name}`) ?? name
  return (
    <Tooltip open={open} onOpenChange={setOpen}>
      <TooltipTrigger
        asChild
        // A tooltip closes when it is pressed, and pressing is all a finger can do.
        onPointerDown={(event) => event.preventDefault()}
        onClick={(event) => {
          event.preventDefault()
          setOpen(true)
        }}
      >
        <div className="flex items-center gap-2 text-xs pointer-coarse:-my-3 pointer-coarse:py-3" tabIndex={0}>
          <span className="hidden text-muted-foreground sm:inline">{label}</span>
          <div
            role="meter"
            aria-label={t('usage.of', { window: label })}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round((used ?? 1) * 100)}
            className="relative h-1.5 w-10 rounded-full bg-muted sm:w-20"
          >
            <div
              className={cn(
                'h-full rounded-full transition-[width] duration-500',
                over ? 'bg-destructive' : near ? 'bg-warning' : 'bg-foreground/70',
              )}
              style={{ width: percent(Math.min(used ?? 1, 1)) }}
            />
            <div
              className="absolute -top-0.5 h-2.5 w-px bg-foreground/70"
              style={{ left: percent(limit) }}
            />
          </div>
          <span className={cn('w-8 tabular-nums', over && 'text-destructive')}>
            {used === undefined ? '?' : percent(used)}
          </span>
        </div>
      </TooltipTrigger>
      <TooltipContent>
        {used === undefined
          ? t('usage.unknown')
          : (status.ceilings[name] ?? limit) > limit
            ? t('usage.paced', { limit: percent(limit), ceiling: percent(status.ceilings[name]) })
            : t('usage.limit', { limit: percent(limit) })}
        {window?.resets_at &&
          ` ${t('usage.resets', { when: when.format(window.resets_at * 1000) })}`}
      </TooltipContent>
    </Tooltip>
  )
}
