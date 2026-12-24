import { memo, useMemo } from 'react'
import type { Analytics } from '@/contracts.gen'
import { Chart, Readout } from '@/components/analytics/Hover'
import { Empty, Panel } from '@/components/analytics/Panel'
import { useHover } from '@/hooks/useHover'
import { useWidth } from '@/hooks/useWidth'
import { weekday, weekdays, whole } from '@/lib/analytics/format'
import { iso, shade, wedge } from '@/lib/analytics/iso'
import { linear } from '@/lib/analytics/scale'
import { week } from '@/lib/analytics/week'
import { t } from '@/lib/i18n'

const HOLE = 1.5
const RING = 0.62
const RIM = HOLE + 7 * RING
const MARGIN = 0.8
const TALLEST = 2.6
const GAP = 0.025
const PAD = 12
const SQRT2 = Math.SQRT2
const COS = Math.cos(Math.PI / 6)
const SIN = Math.sin(Math.PI / 6)

interface Cell {
  day: number
  hour: number
  calls: number
  replies: number
  work: number
  depth: number
}

/** Midnight at the top, as on a clock face, and the hours going round to the right. */
const angle = (hour: number) => -0.75 * Math.PI + (hour / 24) * Math.PI * 2
const nameOf = ({ day, hour }: Cell) => `${day}:${hour}`
const clock = (hour: number) => `${String(hour).padStart(2, '0')}h`

/**
 * The week as a clock face raised in relief: each ring a day of the week, Monday nearest the
 * middle; each slice an hour. How high a cell stands, how much the agents worked then. A hand
 * marks the hour it is now, and the cell it falls on is outlined.
 */
export const Clock = memo(function Clock({ data, now }: { data: Analytics; now: number }) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const { held, drawing } = useHover()
  const { names, pieces, at, height, peak, tint, table } = useMemo(() => {
    const { calls, replies } = week(data)
    const names = weekdays()
    const cells: Cell[] = calls
      .flatMap((hours, day) =>
        hours.map((count, hour) => {
          const middle = angle(hour + 0.5)
          const radius = HOLE + (day + 0.5) * RING
          return { day, hour, calls: count, replies: replies[day][hour], work: count + replies[day][hour], depth: radius * (Math.cos(middle) + Math.sin(middle)) }
        }),
      )
      .sort((one, other) => one.depth - other.depth)
    const most = Math.max(1, ...cells.map(({ work }) => work))
    const lift = linear([0, most], [0.06, TALLEST])
    const raised = (cell: Cell) => (cell.work ? lift(cell.work) : 0.03)
    const scale = Math.max(1, Math.min(width / (2 * SQRT2 * (RIM + MARGIN) * COS), 40))
    const flat = SQRT2 * (RIM + MARGIN) * SIN * scale
    const above = Math.max(flat, ...cells.map((cell) => -iso(scale).at(...spot(cell), raised(cell))[1])) + PAD
    const projection = iso(scale, [width / 2, above])
    const { at } = projection
    const height = above + flat + PAD
    const peak = cells.reduce((best, cell) => (cell.work > best.work ? cell : best), cells[0])
    const tint = (cell: Cell) => `color-mix(in oklch, var(--primary) ${Math.round(18 + (82 * cell.work) / most)}%, var(--card))`
    const table = {
      head: [t('analytics.weekday'), t('analytics.hour'), t('analytics.calls'), t('analytics.replies')],
      rows: cells
        .filter(({ work }) => work)
        .toSorted((one, other) => one.day - other.day || one.hour - other.hour)
        .map(({ day, hour, calls, replies }) => [names[day], `${hour}:00`, calls, replies]),
    }
    const pieces = cells.map((cell) => ({
      cell,
      faces: wedge(projection, 0, 0, HOLE + cell.day * RING + GAP, HOLE + (cell.day + 1) * RING - GAP, angle(cell.hour) + GAP / 2, angle(cell.hour + 1) - GAP / 2, 0, raised(cell)),
    }))
    return { names, pieces, at, height, peak, tint, table }
  }, [data, width])
  const lit = held && pieces.find(({ cell }) => nameOf(cell) === held.mark)?.cell
  const shown = lit ?? peak
  const clockNow = new Date(now * 1000)
  const [today, hourNow] = [weekday(clockNow), clockNow.getHours() + clockNow.getMinutes() / 60]
  return (
    <Panel chapter={4} title={t('analytics.clock')} table={table}>
      <div ref={ref}>
        {peak.work === 0 ? (
          <Empty />
        ) : (
          <Chart>
            <svg role="img" aria-label={t('analytics.clock')} width={width} height={height} className="block overflow-visible" {...drawing}>
              {pieces.map(({ cell, faces }) => {
                const current = cell.day === today && cell.hour === Math.floor(hourNow)
                return (
                  <g key={nameOf(cell)} data-mark={nameOf(cell)} opacity={lit && lit !== cell ? 0.55 : 1} className="rise-up">
                    {faces.walls.map((wall, index) => (
                      <polygon key={index} points={wall} style={{ fill: shade(tint(cell), index === 3 ? 40 : 60) }} />
                    ))}
                    <polygon points={faces.top} style={{ fill: lit === cell ? 'var(--foreground)' : tint(cell) }} stroke={current ? 'var(--destructive)' : undefined} strokeWidth={current ? 1.5 : undefined} />
                  </g>
                )
              })}
              {[0, 3, 6, 9, 12, 15, 18, 21].map((hour) => {
                const [x, y] = at((RIM + 0.45) * Math.cos(angle(hour)), (RIM + 0.45) * Math.sin(angle(hour)))
                return (
                  <text key={hour} x={x} y={y + 3.5} textAnchor="middle" className="pointer-events-none fill-muted-foreground text-[0.625rem] tabular-nums" style={{ paintOrder: 'stroke', stroke: 'var(--card)', strokeWidth: 3 }}>
                    {clock(hour)}
                  </text>
                )
              })}
              <g className="pointer-events-none">
                <polyline points={`${at(0, 0).join(',')} ${at((RIM + 0.15) * Math.cos(angle(hourNow)), (RIM + 0.15) * Math.sin(angle(hourNow))).join(',')}`} fill="none" stroke="var(--destructive)" strokeWidth={1.5} strokeLinecap="round" />
                <circle cx={at(0, 0)[0]} cy={at(0, 0)[1]} r={2.5} fill="var(--destructive)" />
              </g>
              <g className="pointer-events-none" transform={`translate(${at(0, 0)[0]},${at(0, 0)[1]})`}>
                <text y={-6} textAnchor="middle" className="fill-foreground text-[1.125rem] font-semibold" style={{ paintOrder: 'stroke', stroke: 'var(--card)', strokeWidth: 4 }}>
                  {`${names[shown.day]} ${clock(shown.hour)}`}
                </text>
                <text y={10} textAnchor="middle" className="fill-muted-foreground text-[0.5625rem] tracking-[0.12em] uppercase" style={{ paintOrder: 'stroke', stroke: 'var(--card)', strokeWidth: 3 }}>
                  {lit ? whole(lit.work) : t('analytics.clock.busiest')}
                </text>
              </g>
            </svg>
            <p className="mt-1 text-center text-[0.6875rem] text-muted-foreground">{t('analytics.clock.rings', { first: names[0], last: names[6] })}</p>
            {lit && held && (
              <Readout
                at={held}
                width={width}
                title={`${names[lit.day]} ${String(lit.hour).padStart(2, '0')}:00`}
                lines={[
                  { value: whole(lit.calls), label: t('analytics.calls') },
                  { value: whole(lit.replies), label: t('analytics.replies') },
                ]}
              />
            )}
          </Chart>
        )}
      </div>
    </Panel>
  )
})

function spot({ day, hour }: Cell): [number, number] {
  const radius = HOLE + (day + 1) * RING
  const middle = angle(hour + 0.5)
  return [radius * Math.cos(middle), radius * Math.sin(middle)]
}
