import { memo } from 'react'
import type { Analytics } from '@/contracts.gen'
import { Chart, Readout } from '@/components/analytics/Hover'
import { Empty, Legend, Panel } from '@/components/analytics/Panel'
import { useHover } from '@/hooks/useHover'
import { useWidth } from '@/hooks/useWidth'
import { compact, percent, whole } from '@/lib/analytics/format'
import { iso, shade, wedge } from '@/lib/analytics/iso'
import { SERIES } from '@/lib/analytics/palette'
import { type Family, FAMILIES, branches, sectors } from '@/lib/analytics/tools'
import { t } from '@/lib/i18n'
import { toolName } from '@/lib/tools'

const CORE = 1.7
const MIDDLE = 2.7
const OUTER = 4.3
const BODY = 0.45
const FAILING = 0.3
const GAP = 0.012
const PAD = 14
const COS = Math.cos(Math.PI / 6)
const SIN = Math.sin(Math.PI / 6)
/** Twelve o'clock is the back of the floor, so the slices go round as a clock face does. */
const TURN = -0.75 * Math.PI

interface Spot {
  family: Family
  tool?: string
  calls: number
  errors: number
}

interface Piece {
  key: string
  spot: Spot
  inner: number
  outer: number
  start: number
  end: number
  depth: number
}

const hueOf = (family: Family) => SERIES[FAMILIES.indexOf(family)]
const failRate = ({ calls, errors }: Spot) => (calls ? errors / calls : 0)

/**
 * Every tool the agents reached for, as a ring cake: what kind of work in the inner ring, which
 * tool in the outer, each slice as wide as its share of the calls. The calls that failed rise in
 * red at the end of their slice, so the red on the ring is the share of every call that failed.
 */
export const Arsenal = memo(function Arsenal({ data }: { data: Analytics }) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const { held, show, hide } = useHover<Spot>()
  const tree = branches(data.tools)
  const total = tree.reduce((sum, { calls }) => sum + calls, 0)
  const failed = tree.reduce((sum, { errors }) => sum + errors, 0)
  const piece = (key: string, spot: Spot, inner: number, outer: number, start: number, end: number): Piece => {
    const middle = TURN + (start + end) / 2
    return { key, spot, inner, outer, start: TURN + start, end: TURN + end, depth: ((inner + outer) / 2) * (Math.cos(middle) + Math.sin(middle)) }
  }
  const pieces = sectors(tree, ({ calls }) => calls, total || 1)
    .flatMap(({ item: branch, start, end }) => [
      piece(branch.family, { family: branch.family, calls: branch.calls, errors: branch.errors }, CORE, MIDDLE - 0.08, start + GAP, end - GAP),
      ...sectors(branch.tools, ({ calls }) => calls, total || 1, start).map(({ item: leaf, start: from, end: to }) =>
        piece(`${branch.family}-${leaf.tool || 'rest'}`, { family: branch.family, tool: leaf.tool || t('analytics.other'), calls: leaf.calls, errors: leaf.errors }, MIDDLE, OUTER, from + GAP / 2, to - GAP / 2),
      ),
    ])
    .filter(({ start, end }) => end > start)
    .sort((one, other) => one.depth - other.depth)
  const scale = Math.max(1, Math.min(width / (2 * Math.SQRT2 * OUTER * COS + 1), 44))
  const flat = Math.SQRT2 * OUTER * SIN * scale
  const above = flat + (BODY + FAILING) * scale + PAD
  const projection = iso(scale, [width / 2, above])
  const [cx, cy] = projection.at(0, 0)
  const height = above + flat + PAD
  const table = {
    head: [t('analytics.family'), t('analytics.tool'), t('analytics.calls'), t('analytics.errors')],
    rows: tree.flatMap(({ family, tools }) => tools.map(({ tool, calls, errors }) => [t(`analytics.family.${family}`), toolName(tool) || t('analytics.other'), calls, errors])),
  }
  const lit = held?.item
  return (
    <Panel chapter={5} title={t('analytics.arsenal')} table={table}>
      <Legend items={tree.map(({ family }) => ({ label: t(`analytics.family.${family}`), colour: hueOf(family) }))} />
      <div ref={ref}>
        {total === 0 ? (
          <Empty />
        ) : (
          <Chart>
            <svg role="img" aria-label={t('analytics.arsenal')} width={width} height={height} className="block" onPointerLeave={hide}>
              {pieces.map(({ key, spot, inner, outer, start, end }) => {
                const on = !lit || (lit.family === spot.family && (!lit.tool || !spot.tool || lit.tool === spot.tool))
                const hue = spot.tool ? `color-mix(in oklch, ${hueOf(spot.family)} 78%, var(--card))` : hueOf(spot.family)
                const body = wedge(projection, 0, 0, inner, outer, start, end, 0, BODY)
                const rate = spot.tool ? failRate(spot) : 0
                const cap = rate > 0 ? wedge(projection, 0, 0, inner, outer, end - (end - start) * rate, end, BODY, FAILING) : undefined
                return (
                  <g key={key} onPointerMove={(event) => show(spot, event)} opacity={on ? 1 : 0.3} className="rise-up transition-opacity duration-200">
                    {body.walls.map((wall, index) => (
                      <polygon key={index} points={wall} style={{ fill: shade(hue, index === 3 ? 35 : 55) }} />
                    ))}
                    <polygon points={body.top} style={{ fill: hue }} />
                    {cap && (
                      <>
                        {cap.walls.map((wall, index) => (
                          <polygon key={index} points={wall} style={{ fill: shade('var(--destructive)', index === 3 ? 30 : 50) }} />
                        ))}
                        <polygon points={cap.top} fill="var(--destructive)" />
                      </>
                    )}
                  </g>
                )
              })}
              <g className="pointer-events-none" transform={`translate(${cx},${cy})`}>
                <text y={-9} textAnchor="middle" className="fill-foreground text-[1.25rem] font-semibold" style={{ paintOrder: 'stroke', stroke: 'var(--card)', strokeWidth: 4 }}>
                  {compact(lit?.calls ?? total)}
                </text>
                <text y={4} textAnchor="middle" className="fill-muted-foreground text-[0.5625rem] tracking-[0.12em] uppercase" style={{ paintOrder: 'stroke', stroke: 'var(--card)', strokeWidth: 3 }}>
                  {lit ? toolName(lit.tool ?? '') || t(`analytics.family.${lit.family}`) : t('analytics.calls.short')}
                </text>
                <text y={16} textAnchor="middle" className="fill-destructive text-[0.625rem]" style={{ paintOrder: 'stroke', stroke: 'var(--card)', strokeWidth: 3 }}>
                  {t('analytics.failed', { share: percent(lit ? failRate(lit) : failed / total) })}
                </text>
              </g>
            </svg>
            {lit && held && (
              <Readout
                at={held}
                width={width}
                title={t(`analytics.family.${lit.family}`)}
                lines={[
                  { value: whole(lit.calls), label: lit.tool ? toolName(lit.tool) : t('analytics.calls'), colour: hueOf(lit.family) },
                  { value: whole(lit.errors), label: t('analytics.errors'), colour: 'var(--destructive)' },
                  { value: percent(lit.calls / total), label: t('analytics.share') },
                ]}
              />
            )}
          </Chart>
        )}
      </div>
    </Panel>
  )
})
