import { memo, useMemo } from 'react'
import type { Analytics, TurnRecord } from '@/contracts.gen'
import { Chart, Readout } from '@/components/analytics/Hover'
import { Empty, Legend, Panel } from '@/components/analytics/Panel'
import { useHover } from '@/hooks/useHover'
import { useWidth } from '@/hooks/useWidth'
import { moment, whole } from '@/lib/analytics/format'
import { swarm } from '@/lib/analytics/geometry'
import { hueOf, modelName } from '@/lib/analytics/palette'
import { log, sqrt } from '@/lib/analytics/scale'
import { ranked, totalBy } from '@/lib/analytics/slice'
import { t } from '@/lib/i18n'
import { lasted } from '@/lib/time'

const LEAST = 120
const AXIS = 22
const TOP = 36
const nameOf = ({ session, at }: TurnRecord) => `${session}-${at}`
const MARKS = [1, 10, 60, 600, 3600, 4 * 3600]

/**
 * Every turn as one dot on how long it ran, from a second to hours, piled up where they crowd: the
 * width of the swarm is how common that length is. Bigger dots used more tools; a red ring did
 * not finish.
 */
export const Swarm = memo(function Swarm({ data, models }: { data: Analytics; models: Map<string, string> }) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const { held, drawing } = useHover()
  const { x, dots, height, middle, median, longest, longestTurn, table } = useMemo(() => {
    const longest = Math.max(60, ...data.turns.map(({ seconds }) => seconds))
    const x = log([1, longest * 1.2], [10, Math.max(11, width - 10)])
    const mostTools = Math.max(1, ...data.turns.map(({ tools }) => tools))
    const radius = sqrt([0, mostTools], [3, width < 520 ? 7 : 12])
    const dots = swarm(data.turns, ({ seconds }) => x(seconds), ({ tools }) => radius(tools), 0.75)
    const height = Math.max(LEAST, 2 * Math.max(0, ...dots.map(({ y, r }) => Math.abs(y) + r)) + 12)
    const middle = TOP + height / 2
    const lengths = data.turns.map(({ seconds }) => seconds).toSorted((one, other) => one - other)
    const median = lengths[Math.floor(lengths.length / 2)] ?? 0
    const longestTurn = dots.reduce<(typeof dots)[number] | undefined>((best, dot) => (!best || dot.seconds > best.seconds ? dot : best), undefined)
    const table = {
      head: [t('analytics.start'), t('analytics.project'), t('analytics.model'), t('analytics.span'), t('analytics.tools'), t('analytics.outcome')],
      rows: data.turns.map(({ at, project, model, seconds, tools, outcome }) => [moment(at), project, modelName(model), lasted(seconds), tools, t(`analytics.outcome.${outcome}`)]),
    }
    return { x, dots, height, middle, median, longest, longestTurn, table }
  }, [data.turns, width])
  const used = ranked(totalBy(data.turns, ({ model }) => model, () => 1))
  const lit = held && dots.find((dot) => nameOf(dot) === held.mark)
  return (
    <Panel chapter={9} title={t('analytics.swarm')} table={table}>
      <Legend items={used.map((model) => ({ label: modelName(model), colour: hueOf(models, model) }))} />
      <div ref={ref}>
        {dots.length === 0 ? (
          <Empty />
        ) : (
          <Chart>
            <svg role="img" aria-label={t('analytics.swarm')} width={width} height={TOP + height + AXIS} className="rise block overflow-visible" {...drawing}>
              {MARKS.filter((mark) => mark <= longest * 1.2).map((mark) => (
                <g key={mark} transform={`translate(${x(mark)},0)`}>
                  <line y1={TOP} y2={TOP + height} stroke="var(--border)" />
                  <text y={TOP + height + 15} textAnchor="middle" className="fill-muted-foreground text-[0.625rem]">
                    {lasted(mark)}
                  </text>
                </g>
              ))}
              {dots.map((dot) => (
                <g key={nameOf(dot)} data-mark={nameOf(dot)}>
                  <circle cx={dot.x} cy={middle + dot.y} r={dot.r + 4} fill="transparent" />
                  <circle
                    cx={dot.x}
                    cy={middle + dot.y}
                    r={dot.r}
                    fill={hueOf(models, dot.model)}
                    fillOpacity={lit ? (lit === dot ? 1 : 0.35) : 0.9}
                    stroke={dot.outcome === 'completed' ? 'var(--card)' : 'var(--destructive)'}
                    strokeWidth={dot.outcome === 'completed' ? 1 : 2}
                  />
                </g>
              ))}
              {!lit && longestTurn && (
                <g className="pointer-events-none">
                  <line x1={x(median)} x2={x(median)} y1={TOP - 20} y2={TOP + height} stroke="var(--foreground)" strokeOpacity={0.5} strokeDasharray="3 3" />
                  <text x={x(median) + 4} y={TOP - 22} className="fill-muted-foreground font-mono text-[0.625rem]">
                    {t('analytics.median', { span: lasted(median) })}
                  </text>
                  <line x1={longestTurn.x} x2={longestTurn.x} y1={middle + longestTurn.y - longestTurn.r} y2={TOP - 4} stroke="var(--primary)" />
                  <text x={longestTurn.x - 4} y={TOP - 6} textAnchor="end" className="fill-primary font-mono text-[0.625rem] font-semibold" style={{ paintOrder: 'stroke', stroke: 'var(--card)', strokeWidth: 3 }}>
                    {t('analytics.longest', { span: lasted(longestTurn.seconds), project: longestTurn.project })}
                  </text>
                </g>
              )}
            </svg>
            {lit && held && (
              <Readout
                at={held}
                width={width}
                title={moment(lit.at)}
                lines={[
                  { value: lasted(lit.seconds), label: t('analytics.span'), colour: hueOf(models, lit.model) },
                  { value: whole(lit.tools), label: t('analytics.tools') },
                  { value: lit.project, label: modelName(lit.model) },
                  { value: t(`analytics.outcome.${lit.outcome}`), label: t(`analytics.sender.${lit.sender}`) },
                ]}
              />
            )}
          </Chart>
        )}
      </div>
    </Panel>
  )
})
