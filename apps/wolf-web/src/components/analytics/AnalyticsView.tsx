import { useMemo, useState } from 'react'
import { Icon } from '@/components/Icon'
import { Spinner } from '@/components/Spinner'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useAnalytics } from '@/hooks/useAnalytics'
import { useStored } from '@/hooks/useStored'
import { moment } from '@/lib/analytics/format'
import { RANGES, type Range } from '@/lib/analytics/slice'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

const EVERY = '\u0000every'

/** What the agents of this deployment did and spent, as charts over one slice of time and projects. */
export function AnalyticsView() {
  const { analytics, readAt, reading, error } = useAnalytics()
  const [range, setRange] = useStored<Range>('wolf.analytics.range', 'month')
  const [project, setProject] = useState<string>()
  const projects = useMemo(
    () => (analytics ? [...new Set([...analytics.turns, ...analytics.commits].map(({ project }) => project))].sort() : []),
    [analytics],
  )
  return (
    <main className="min-w-0 flex-1 overflow-y-auto">
      <div className="mx-auto max-w-7xl space-y-4 p-4 sm:p-6">
        <div className="flex flex-wrap items-center gap-2">
          <div role="radiogroup" aria-label={t('analytics.range')} className="flex rounded-lg border bg-card p-0.5">
            {RANGES.map((each) => (
              <button
                key={each}
                role="radio"
                aria-checked={range === each}
                className={cn(
                  'rounded-md px-2.5 py-1 text-xs outline-none focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:py-2',
                  range === each ? 'bg-primary font-medium text-primary-foreground' : 'text-muted-foreground hover:text-foreground',
                )}
                onClick={() => setRange(() => each)}
              >
                {t(`analytics.range.${each}`)}
              </button>
            ))}
          </div>
          <Select value={project ?? EVERY} onValueChange={(chosen) => setProject(chosen === EVERY ? undefined : chosen)}>
            <SelectTrigger aria-label={t('analytics.project')} className="h-8! min-w-44 gap-1.5 text-xs">
              <Icon name="folder" className="text-[1rem]! text-muted-foreground" />
              <SelectValue />
            </SelectTrigger>
            <SelectContent position="popper">
              <SelectItem value={EVERY}>{t('analytics.projects.all')}</SelectItem>
              {projects.map((name) => (
                <SelectItem key={name} value={name}>
                  {name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {readAt && (
            <p className="ml-auto flex items-center gap-1.5 text-xs text-muted-foreground">
              {reading ? <Spinner className="size-3.5" /> : <Icon name="schedule" className="text-[0.875rem]!" />}
              {t('analytics.read', { when: moment(readAt) })}
            </p>
          )}
        </div>
        {error && !analytics && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
        {!analytics && !error && <Spinner className="mx-auto mt-16 size-6" />}
      </div>
    </main>
  )
}
