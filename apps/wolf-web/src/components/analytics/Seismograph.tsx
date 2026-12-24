import { memo } from 'react'
import type { Analytics, CommitTally } from '@/contracts.gen'
import { Chart, Readout } from '@/components/analytics/Hover'
import { Empty, Legend, Panel } from '@/components/analytics/Panel'
import { useHover } from '@/hooks/useHover'
import { useWidth } from '@/hooks/useWidth'
import { day, moment, whole } from '@/lib/analytics/format'
import { linear, sqrt } from '@/lib/analytics/scale'
import { daysBetween, ranked, totalBy } from '@/lib/analytics/slice'
import { t } from '@/lib/i18n'

const LANE = 64
const LABEL = 112
const AXIS = 22
const HOUR = 3600
const FLAG = 8
const nameOf = ({ project, hour, wolf }: CommitTally) => `${project}-${hour}-${wolf}`
const WOLF = 'var(--primary)'
const PERSON = 'var(--foreground)'
// One tremor: up as far as the lines added, down as far as the lines removed, dying away.
const TREMOR: [number, 'up' | 'down', number][] = [
  [-3, 'up', 0],
  [-2, 'up', 0.3],
  [-1, 'down', 0.45],
  [0, 'up', 1],
  [1, 'down', 1],
  [2, 'up', 0.45],
  [3, 'down', 0.25],
  [4, 'up', 0],
]

/**
 * The commits of each project as the trace of a seismograph: what an hour added rises above the
 * line, what it took away falls below it. Mr. Wolf's own in yellow, a person's alone in cream,
 * and a flag where an agent opened a pull request.
 */
export const Seismograph = memo(function Seismograph({ data }: { data: Analytics }) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const { held, drawing } = useHover()
  const projects = ranked(totalBy(data.commits, ({ project }) => project, ({ commits }) => commits))
  const pulled = ranked(totalBy(data.pulls, ({ project }) => project, () => 1)).filter((project) => !projects.includes(project))
  const lanes = [...projects, ...pulled]
  const times = [...data.commits.map(({ hour }) => hour), ...data.pulls.map(({ at }) => at)]
  const first = Math.min(...times)
  const last = Math.max(...times) + HOUR
  const narrow = width < 520
  const label = narrow ? 0 : LABEL
  const x = linear([first, last], [label, Math.max(label + 1, width - FLAG)])
  const peak = Math.max(1, ...data.commits.flatMap(({ added, removed }) => [added, removed]))
  const reach = sqrt([0, peak], [0, LANE / 2 - 6])
  const lane = (project: string) => lanes.indexOf(project) * (LANE + (narrow ? 14 : 0)) + (narrow ? 14 : 0) + LANE / 2
  const height = lanes.length * (LANE + (narrow ? 14 : 0))
  const days = times.length ? daysBetween(first, last) : []
  const every = Math.max(1, Math.ceil(days.length / Math.max(1, Math.floor((width - label) / 64))))
  const step = Math.max(1.25, Math.min(3, ((width - label) / Math.max(1, (last - first) / HOUR)) * 0.3))
  const tremor = ({ hour, project, added, removed }: CommitTally) =>
    TREMOR.map(([offset, way, share]) => `${x(hour + HOUR / 2) + offset * step},${lane(project) + (way === 'up' ? -reach(added) : reach(removed)) * share}`).join(' ')
  const table = {
    head: [t('analytics.hour'), t('analytics.project'), t('analytics.by'), t('analytics.commits'), t('analytics.added'), t('analytics.removed')],
    rows: data.commits
      .toSorted((one, other) => one.hour - other.hour)
      .map(({ hour, project, wolf, commits, added, removed }) => [moment(hour), project, t(wolf ? 'analytics.by.wolf' : 'analytics.by.person'), commits, added, removed]),
  }
  const shaken = held && data.commits.find((tally) => nameOf(tally) === held.mark)
  return (
    <Panel chapter={6} title={t('analytics.seismograph')} table={table}>
      <Legend
        shape="line"
        items={[
          { label: t('analytics.by.wolf'), colour: WOLF },
          { label: t('analytics.by.person'), colour: PERSON },
          { label: t('analytics.pull'), colour: 'var(--destructive)' },
        ]}
      />
      <div ref={ref}>
        {lanes.length === 0 ? (
          <Empty />
        ) : (
          <Chart>
            <div className="draw relative">
              <svg role="img" aria-label={t('analytics.seismograph')} width={width} height={height + AXIS} className="block" {...drawing}>
                {days.map((at, index) =>
                  index % every ? null : (
                    <g key={at} transform={`translate(${x(Math.max(at, first))},0)`}>
                      <line y2={height} stroke="var(--border)" strokeOpacity={0.6} />
                      <text y={height + 15} textAnchor={index === 0 ? 'start' : 'middle'} className="fill-muted-foreground text-[0.625rem]">
                        {day(at)}
                      </text>
                    </g>
                  ),
                )}
                {lanes.map((project) => (
                  <g key={project}>
                    <line x1={label} x2={width} y1={lane(project)} y2={lane(project)} stroke="var(--muted-foreground)" strokeOpacity={0.35} />
                    <text x={0} y={narrow ? lane(project) - LANE / 2 - 2 : lane(project) + 4} className="fill-foreground text-[0.6875rem]">
                      {project.length > 16 && !narrow ? `${project.slice(0, 15)}…` : project}
                    </text>
                  </g>
                ))}
                {data.commits.map((tally) => {
                  const [at, mid] = [x(tally.hour + HOUR / 2), lane(tally.project)]
                  const lit = shaken === tally
                  return (
                    <g key={nameOf(tally)} data-mark={nameOf(tally)}>
                      <rect x={at - 6} y={mid - LANE / 2} width={12} height={LANE} fill="transparent" />
                      <polyline points={tremor(tally)} fill="none" stroke={tally.wolf ? WOLF : PERSON} strokeWidth={lit ? 2 : 1.25} strokeLinejoin="round" strokeOpacity={shaken && !lit ? 0.45 : 1} />
                    </g>
                  )
                })}
                {data.pulls.map(({ url, at, project }) => (
                  <g key={url} transform={`translate(${x(at)},${lane(project) - LANE / 2 + 2})`}>
                    <title>{url}</title>
                    <line y1={-2} y2={10} stroke="var(--destructive)" />
                    <path d="M0,-2L7,1L0,4Z" fill="var(--destructive)" />
                  </g>
                ))}
              </svg>
            </div>
            {shaken && held && (
              <Readout
                at={held}
                width={width}
                title={moment(shaken.hour)}
                lines={[
                  { value: shaken.project, label: t(shaken.wolf ? 'analytics.by.wolf' : 'analytics.by.person'), colour: shaken.wolf ? WOLF : PERSON },
                  { value: whole(shaken.commits), label: t('analytics.commits') },
                  { value: `+${whole(shaken.added)}`, label: t('analytics.added') },
                  { value: `−${whole(shaken.removed)}`, label: t('analytics.removed') },
                ]}
              />
            )}
          </Chart>
        )}
      </div>
    </Panel>
  )
})
