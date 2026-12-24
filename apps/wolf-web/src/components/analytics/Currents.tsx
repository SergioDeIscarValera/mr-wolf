import { memo } from 'react'
import type { Analytics, TurnRecord } from '@/contracts.gen'
import { Chart, Readout } from '@/components/analytics/Hover'
import { Empty, Panel } from '@/components/analytics/Panel'
import { useHover } from '@/hooks/useHover'
import { useWidth } from '@/hooks/useWidth'
import { percent, whole } from '@/lib/analytics/format'
import { type Ribbon, alluvial } from '@/lib/analytics/flows'
import { OTHERS, hueOf, modelName } from '@/lib/analytics/palette'
import { t } from '@/lib/i18n'

const HEIGHT = 300
const NODE = 10
const LABELS = 112

const nameOf = ({ source, from, to }: Ribbon) => JSON.stringify([source, from.column, from.key, to.key])

/**
 * Every turn as a thread from the project it was asked in, through the model that ran it, to how
 * it ended. A thread keeps its project's colour all the way, so a project is followed by eye.
 */
export const Currents = memo(function Currents({ data, projects }: { data: Analytics; projects: Map<string, string> }) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const { held, drawing } = useHover()
  const projectOf = (project: string) => (projects.has(project) ? project : OTHERS)
  const paths = data.turns.map(({ project, model, outcome }) => [projectOf(project), model, outcome])
  const { nodes, ribbons } = alluvial(paths, HEIGHT)
  const narrow = width < 520
  const inset = narrow ? 0 : LABELS
  const columnX = (column: number) => inset + (column * (width - 2 * inset - NODE)) / 2
  const name = (column: number, key: string) =>
    column === 0 ? (key === OTHERS ? t('analytics.other') : key) : column === 1 ? modelName(key) : t(`analytics.outcome.${key as TurnRecord['outcome']}`)
  const ribbon = ({ from, to, out, into, width: thickness }: Ribbon) => {
    const [x0, x1] = [columnX(from.column) + NODE, columnX(to.column)]
    const [y0, y1] = [from.y + out + thickness / 2, to.y + into + thickness / 2]
    const bend = (x1 - x0) / 2
    return `M${x0},${y0}C${x0 + bend},${y0} ${x1 - bend},${y1} ${x1},${y1}`
  }
  const total = data.turns.length
  const table = {
    head: [t('analytics.project'), t('analytics.model'), t('analytics.outcome'), t('analytics.turns')],
    rows: ribbons
      .filter(({ from }) => from.column === 1)
      .map(({ source, from, to, value }) => [name(0, source), name(1, from.key), name(2, to.key), value]),
  }
  const lit = held && ribbons.find((one) => nameOf(one) === held.mark)
  return (
    <Panel chapter={7} title={t('analytics.currents')} table={table}>
      <div ref={ref}>
        {total === 0 ? (
          <Empty />
        ) : (
          <Chart>
            <svg role="img" aria-label={t('analytics.currents')} width={width} height={HEIGHT + 4} className="block overflow-visible" {...drawing}>
              {ribbons.map((one) => (
                <path
                  key={nameOf(one)}
                  data-mark={nameOf(one)}
                  d={ribbon(one)}
                  fill="none"
                  stroke={hueOf(projects, one.source)}
                  strokeWidth={Math.max(1, one.width)}
                  strokeOpacity={lit ? (lit.source === one.source ? 0.75 : 0.08) : 0.42}
                  className="transition-[stroke-opacity] duration-200"
                />
              ))}
              {nodes.map(({ column, key, y, height }) => {
                const before = narrow ? column === 2 : column === 0
                return (
                  <g key={`${column}-${key}`}>
                    <rect x={columnX(column)} y={y} width={NODE} height={Math.max(1, height)} rx={2} fill={column === 0 ? hueOf(projects, key) : column === 2 && key !== 'completed' ? 'var(--blood)' : 'var(--foreground)'} />
                    {height >= 9 && (
                      <text
                        x={before ? columnX(column) - 6 : columnX(column) + NODE + 6}
                        y={y + height / 2 + 3.5}
                        textAnchor={before ? 'end' : 'start'}
                        className="pointer-events-none fill-foreground text-[0.6875rem]"
                        style={{ paintOrder: 'stroke', stroke: 'var(--card)', strokeWidth: 3 }}
                      >
                        {name(column, key)}
                      </text>
                    )}
                  </g>
                )
              })}
            </svg>
            {lit && held && (
              <Readout
                at={held}
                width={width}
                title={name(0, lit.source)}
                lines={[
                  { value: whole(lit.value), label: `${name(lit.from.column, lit.from.key)} → ${name(lit.to.column, lit.to.key)}`, colour: hueOf(projects, lit.source) },
                  { value: percent(lit.value / total), label: t('analytics.share') },
                ]}
              />
            )}
          </Chart>
        )}
      </div>
    </Panel>
  )
})
