import { type MouseEvent, memo } from 'react'
import type { Analytics } from '@/contracts.gen'
import { Chart, Readout } from '@/components/analytics/Hover'
import { Empty, Legend, Panel } from '@/components/analytics/Panel'
import { useHover } from '@/hooks/useHover'
import { useWidth } from '@/hooks/useWidth'
import { compact, day, whole } from '@/lib/analytics/format'
import { type Point, band, river } from '@/lib/analytics/geometry'
import { hueOf, modelName } from '@/lib/analytics/palette'
import { clamp, linear } from '@/lib/analytics/scale'
import { dayOf, ranked, totalBy } from '@/lib/analytics/slice'
import { t } from '@/lib/i18n'

const HEIGHT = 220
const AXIS = 20
const TOP = 24

/**
 * What the models wrote, day by day, as one river whose currents are the models. Only what they
 * wrote: what they read back from the cache is a thousand times more and would drown the rest.
 */
export const River = memo(function River({ data, days, models }: { data: Analytics; days: number[]; models: Map<string, string> }) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const { held, show, drawing } = useHover<number>()
  const written = totalBy(data.tokens, ({ model }) => model, ({ tokens }) => tokens.output)
  const names = ranked(written).filter((model) => (written.get(model) ?? 0) > 0)
  const index = new Map(days.map((at, slot) => [at, slot]))
  const layers = names.map(() => new Array<number>(days.length).fill(0))
  for (const { model, hour, tokens } of data.tokens) {
    const slot = index.get(dayOf(hour))
    if (slot !== undefined && names.includes(model)) layers[names.indexOf(model)][slot] += tokens.output
  }
  const { floors, tops } = river(layers)
  const extent = Math.max(1, ...tops.flat().map(Math.abs), ...floors.flat().map(Math.abs))
  const x = linear([0, Math.max(1, days.length - 1)], [0, width])
  const y = linear([-extent, extent], [HEIGHT - 4, TOP])
  const totals = days.map((_, slot) => layers.reduce((sum, layer) => sum + layer[slot], 0))
  const peak = totals.indexOf(Math.max(...totals))
  const crest = y(Math.max(0, ...tops.map((layer) => layer[peak] ?? 0)))
  const anchor = x(peak) > width - 90 ? 'end' : x(peak) < 90 ? 'start' : 'middle'
  const every = Math.max(1, Math.ceil(days.length / Math.max(1, Math.floor(width / 70))))
  const table = {
    head: [t('analytics.day'), ...names.map(modelName)],
    rows: days.map((at, slot) => [day(at), ...layers.map((layer) => layer[slot])]),
  }
  const hovered = held?.item
  const point = (event: MouseEvent<Element>) => {
    const left = event.currentTarget.getBoundingClientRect().left
    show(clamp(Math.round(((event.clientX - left) / width) * (days.length - 1)), 0, days.length - 1), event)
  }
  return (
    <Panel chapter={2} title={t('analytics.river')} table={table}>
      <Legend items={names.map((model) => ({ label: modelName(model), colour: hueOf(models, model) }))} />
      <div ref={ref}>
        {names.length === 0 || days.length < 2 ? (
          <Empty />
        ) : (
          <Chart>
            <svg
              role="img"
              aria-label={t('analytics.river')}
              width={width}
              height={HEIGHT + AXIS}
              className="block"
              onPointerMove={point}
              onClick={point}
              {...drawing}
            >
              <line x1={0} x2={width} y1={y(0)} y2={y(0)} stroke="var(--border)" />
              {names.map((model, layer) => {
                const top: Point[] = tops[layer].map((value, slot) => [x(slot), y(value)])
                const floor: Point[] = floors[layer].map((value, slot) => [x(slot), y(value)])
                return <path key={model} d={band(top, floor)} fill={hueOf(models, model)} fillOpacity={hovered === undefined ? 0.85 : 0.6} stroke="var(--card)" strokeWidth={1} className="rise" />
              })}
              {hovered === undefined && peak >= 0 && (
                <g className="pointer-events-none">
                  <line x1={x(peak)} x2={x(peak)} y1={crest - 2} y2={TOP - 8} stroke="var(--primary)" />
                  <text x={x(peak)} y={TOP - 12} textAnchor={anchor} className="fill-primary font-mono text-[0.6875rem] font-semibold">
                    {t('analytics.peak', { when: day(days[peak]), value: compact(totals[peak]) })}
                  </text>
                </g>
              )}
              {hovered !== undefined && <line x1={x(hovered)} x2={x(hovered)} y1={0} y2={HEIGHT} stroke="var(--foreground)" strokeOpacity={0.6} />}
              {days.map((at, slot) =>
                slot % every ? null : (
                  <text key={at} x={x(slot)} y={HEIGHT + 14} textAnchor={slot === 0 ? 'start' : slot === days.length - 1 ? 'end' : 'middle'} className="fill-muted-foreground text-[0.625rem]">
                    {day(at)}
                  </text>
                ),
              )}
            </svg>
            {hovered !== undefined && held && (
              <Readout
                at={held}
                width={width}
                title={day(days[hovered])}
                lines={[
                  { value: compact(totals[hovered]), label: t('analytics.river.total') },
                  ...names.map((model, layer) => ({ value: whole(layers[layer][hovered]), label: modelName(model), colour: hueOf(models, model) })),
                ]}
              />
            )}
          </Chart>
        )}
      </div>
    </Panel>
  )
})
