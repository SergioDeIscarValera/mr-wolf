import { useMemo, useState } from 'react'
import { Arsenal } from '@/components/analytics/Arsenal'
import { Briefcase } from '@/components/analytics/Briefcase'
import { City } from '@/components/analytics/City'
import { Clock } from '@/components/analytics/Clock'
import { Crew } from '@/components/analytics/Crew'
import { Currents } from '@/components/analytics/Currents'
import { Reveal } from '@/components/analytics/Panel'
import { Podium } from '@/components/analytics/Podium'
import { PosterWindow } from '@/components/analytics/PosterWindow'
import { River } from '@/components/analytics/River'
import { Seismograph } from '@/components/analytics/Seismograph'
import { Swarm } from '@/components/analytics/Swarm'
import { Tiles } from '@/components/analytics/Tiles'
import { Icon } from '@/components/Icon'
import { Spinner } from '@/components/Spinner'
import { Button } from '@/components/ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import type { Analytics } from '@/contracts.gen'
import { useAnalytics } from '@/hooks/useAnalytics'
import { usePeople } from '@/hooks/usePeople'
import { useStored } from '@/hooks/useStored'
import { moment } from '@/lib/analytics/format'
import { hues } from '@/lib/analytics/palette'
import { RANGES, type Range, daysBetween, ranked, sliced, tokenSum, totalBy } from '@/lib/analytics/slice'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

const EVERY = '\u0000every'
const DAY = 24 * 3600

/** Colours given once, over everything ever recorded: a model or a project keeps its hue whatever is sliced. */
function colours({ tokens, turns, files }: Analytics) {
  return {
    models: hues(ranked(totalBy(tokens, ({ model }) => model, ({ tokens }) => tokenSum(tokens)))),
    projects: hues(ranked(totalBy(turns, ({ project }) => project, () => 1))),
    extensions: hues(ranked(totalBy(files, ({ extension }) => extension, ({ written, edited }) => written + edited))),
  }
}

/**
 * The days the agents worked in, never fewer than the two a line needs. Not those of the commits: a
 * repository brings its whole history with it, from long before any agent touched it.
 */
function daysWorked({ tokens, turns, tools, pulls, files }: Analytics): number[] {
  const moments = [
    ...tokens.map(({ hour }) => hour),
    ...turns.map(({ at }) => at),
    ...tools.map(({ hour }) => hour),
    ...pulls.map(({ at }) => at),
    ...files.map(({ hour }) => hour),
  ]
  if (moments.length === 0) return []
  const last = Math.max(...moments)
  return daysBetween(Math.min(...moments, last - DAY), last)
}

/** What the agents of this deployment did and spent, as charts over one slice of time and projects. */
export function AnalyticsView() {
  const { analytics, readAt, reading, error } = useAnalytics()
  const { several } = usePeople()
  const [range, setRange] = useStored<Range>('wolf.analytics.range', 'month')
  const [project, setProject] = useState<string>()
  const [sharing, setSharing] = useState(false)
  const palette = useMemo(() => analytics && colours(analytics), [analytics])
  const data = useMemo(() => analytics && sliced(analytics, { range, project }), [analytics, range, project])
  const days = useMemo(() => (data ? daysWorked(data) : []), [data])
  const slice = useMemo(() => data && palette && days.length > 0 && { data, days, models: palette.models, range }, [data, days, palette, range])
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
          <Button variant="outline" size="sm" className="h-8 text-xs" disabled={!slice} onClick={() => setSharing(true)}>
            <Icon name="ios_share" className="text-[1rem]!" />
            {t('analytics.poster')}
          </Button>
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
        {!analytics || !data || !palette ? (
          !error && <Spinner className="mx-auto mt-16 size-6" />
        ) : (
          <div className="space-y-4">
            <Tiles data={data} days={days} />
            <Reveal chapter={1} title={t('analytics.city')}>
              <City data={data} days={days} models={palette.models} />
            </Reveal>
            <Reveal chapter={2} title={t('analytics.river')}>
              <River data={data} days={days} models={palette.models} />
            </Reveal>
            <Reveal chapter={3} title={t('analytics.podium')}>
              <Podium data={data} models={palette.models} />
            </Reveal>
            <div className="grid gap-4 lg:grid-cols-2">
              <Reveal chapter={4} title={t('analytics.clock')}>
                <Clock data={data} now={readAt ?? data.generated_at} />
              </Reveal>
              <Reveal chapter={5} title={t('analytics.arsenal')}>
                <Arsenal data={data} />
              </Reveal>
            </div>
            <Reveal chapter={6} title={t('analytics.seismograph')}>
              <Seismograph data={data} />
            </Reveal>
            <div className="grid gap-4 lg:grid-cols-2">
              <Reveal chapter={7} title={t('analytics.currents')}>
                <Currents data={data} projects={palette.projects} />
              </Reveal>
              <Reveal chapter={8} title={t('analytics.briefcase')}>
                <Briefcase data={data} extensions={palette.extensions} />
              </Reveal>
            </div>
            <Reveal chapter={9} title={t('analytics.swarm')}>
              <Swarm data={data} models={palette.models} />
            </Reveal>
            {several && (
              <Reveal chapter={10} title={t('analytics.crew')}>
                <Crew data={data} models={palette.models} />
              </Reveal>
            )}
          </div>
        )}
      </div>
      {sharing && slice && <PosterWindow slice={slice} onClose={() => setSharing(false)} />}
    </main>
  )
}
