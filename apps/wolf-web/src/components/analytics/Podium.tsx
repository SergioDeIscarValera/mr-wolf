import { memo } from 'react'
import type { Analytics } from '@/contracts.gen'
import { Chart, Readout } from '@/components/analytics/Hover'
import { Empty, Legend, Panel } from '@/components/analytics/Panel'
import { useHover } from '@/hooks/useHover'
import { useWidth } from '@/hooks/useWidth'
import { compact, percent, whole } from '@/lib/analytics/format'
import { footprint, iso, prism, shade } from '@/lib/analytics/iso'
import { hueOf, modelName } from '@/lib/analytics/palette'
import { sqrt } from '@/lib/analytics/scale'
import { groupBy, ranked, tokenSum, totalBy } from '@/lib/analytics/slice'
import { t } from '@/lib/i18n'

// How many columns, how far apart, and the room about them: its edge, and the names at their feet.
const WIDE = { shown: 10, step: 1.7, pad: 24, names: 92, letters: 18 }
const NARROW = { shown: 6, step: 2.2, pad: 8, names: 72, letters: 14 }
const TALLEST = 7
const HIGHEST = 230

/** What was spent out of the reach of whoever looks is told, but not where. */
const projectName = (project: string) => project || t('analytics.elsewhere')

interface Column {
  project: string
  name: string
  total: number
  /** Bottom up, the largest last, each with the share of the column under it and its own. */
  layers: { model: string; tokens: number; under: number; share: number }[]
  commits: number
  pulls: number
}

/**
 * The projects as columns on a podium, the costliest first: how tall, how many tokens it spent;
 * its layers, which models spent them, the one that spent most on top. At its foot, what it gave
 * back: commits and pull requests.
 */
export const Podium = memo(function Podium({ data, models }: { data: Analytics; models: Map<string, string> }) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const { held, drawing } = useHover()
  const totals = totalBy(data.tokens, ({ project }) => project, ({ tokens }) => tokenSum(tokens))
  const byProject = groupBy(data.tokens, ({ project }) => project)
  const commits = totalBy(data.commits, ({ project }) => project, ({ commits }) => commits)
  const pulls = totalBy(data.pulls, ({ project }) => project, () => 1)
  const columns: Column[] = ranked(totals)
    .slice(0, WIDE.shown)
    .map((project) => {
      const spent = totalBy(byProject.get(project) ?? [], ({ model }) => model, ({ tokens }) => tokenSum(tokens))
      const total = totals.get(project) ?? 0
      const stacked = ranked(spent).reverse()
      const shares = stacked.map((model) => (spent.get(model) ?? 0) / Math.max(1, total))
      return {
        project,
        name: projectName(project),
        total,
        layers: stacked.map((model, index) => ({
          model,
          tokens: spent.get(model) ?? 0,
          under: shares.slice(0, index).reduce((sum, share) => sum + share, 0),
          share: shares[index],
        })),
        commits: commits.get(project) ?? 0,
        pulls: pulls.get(project) ?? 0,
      }
    })
  const narrow = width < 520
  const { step, pad, names, letters, shown: fit } = narrow ? NARROW : WIDE
  const shown = columns.slice(0, fit)
  const length = Math.max(1, shown.length * step)
  const room = footprint(length, 1)
  const scale = Math.max(1, Math.min((width - 2 * pad - names) / room.width, 48))
  const most = Math.max(1, ...columns.map(({ total }) => total))
  const rise = sqrt([0, most], [0.2, Math.min(TALLEST, HIGHEST / scale)])
  const above = pad + 18 + Math.max(0, ...shown.map(({ total }, index) => -iso(scale).at(index * step, 0, rise(total))[1]))
  const projection = iso(scale, [pad + names + footprint(0, 1).width * scale, above])
  const { at } = projection
  const height = above + room.height * scale + names
  const used = ranked(totalBy(data.tokens, ({ model }) => model, ({ tokens }) => tokenSum(tokens)))
  const table = {
    head: [t('analytics.project'), t('analytics.tile.tokens'), t('analytics.commits'), t('analytics.tile.pulls')],
    rows: ranked(totals).map((project) => [projectName(project), totals.get(project) ?? 0, commits.get(project) ?? 0, pulls.get(project) ?? 0]),
  }
  const lit = held && shown.find(({ project }) => project === held.mark)
  return (
    <Panel chapter={3} title={t('analytics.podium')} table={table}>
      <Legend items={used.map((model) => ({ label: modelName(model), colour: hueOf(models, model) }))} />
      <div ref={ref}>
        {columns.length === 0 ? (
          <Empty />
        ) : (
          <Chart>
            <svg role="img" aria-label={t('analytics.podium')} width={width} height={height} className="block overflow-visible" {...drawing}>
              {shown.map((column, index) => {
                const x = index * step
                const tall = rise(column.total)
                const [topX, topY] = at(x + 0.5, 0.5, tall)
                const [baseX, baseY] = at(x, 1)
                return (
                  <g key={column.project} data-mark={column.project} opacity={lit && lit !== column ? 0.4 : 1} className="rise-up transition-opacity duration-150">
                    {column.layers.map(({ model, under, share }) => {
                      const faces = prism(projection, x, 0, 1, 1, under * tall, share * tall)
                      const hue = hueOf(models, model)
                      return (
                        <g key={model}>
                          <polygon points={faces.left} style={{ fill: shade(hue, 30) }} stroke="var(--card)" strokeWidth={0.5} />
                          <polygon points={faces.right} style={{ fill: shade(hue, 55) }} stroke="var(--card)" strokeWidth={0.5} />
                          <polygon points={faces.top} style={{ fill: hue }} />
                        </g>
                      )
                    })}
                    <text x={topX} y={topY - 8} textAnchor="middle" className="pointer-events-none fill-foreground text-[0.6875rem] font-semibold">
                      {compact(column.total)}
                    </text>
                    <g transform={`rotate(-30 ${baseX - 4} ${baseY + 10})`} className="pointer-events-none">
                      <text x={baseX - 4} y={baseY + 10} textAnchor="end" className="fill-foreground text-[0.6875rem]">
                        {column.name.length > letters ? `${column.name.slice(0, letters - 1)}…` : column.name}
                      </text>
                      {!narrow && (column.commits > 0 || column.pulls > 0) && (
                        <text x={baseX - 4} y={baseY + 22} textAnchor="end" className="fill-muted-foreground font-mono text-[0.5625rem]">
                          {[column.commits && t('analytics.podium.commits', { count: column.commits }), column.pulls && t('analytics.podium.pulls', { count: column.pulls })].filter(Boolean).join(' · ')}
                        </text>
                      )}
                    </g>
                  </g>
                )
              })}
            </svg>
            {lit && held && (
              <Readout
                at={held}
                width={width}
                title={lit.name}
                lines={[
                  { value: compact(lit.total), label: t('analytics.tile.tokens') },
                  ...lit.layers.map(({ model, share }) => ({ value: percent(share), label: modelName(model), colour: hueOf(models, model) })),
                  { value: whole(lit.commits), label: t('analytics.commits') },
                  { value: whole(lit.pulls), label: t('analytics.tile.pulls') },
                ]}
              />
            )}
          </Chart>
        )}
      </div>
    </Panel>
  )
})
