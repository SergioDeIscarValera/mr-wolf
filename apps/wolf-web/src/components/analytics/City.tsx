import { memo, useMemo } from 'react'
import type { Analytics } from '@/contracts.gen'
import { Chart, Readout, Spotlight } from '@/components/analytics/Hover'
import { Empty, Legend, Panel } from '@/components/analytics/Panel'
import { useHover } from '@/hooks/useHover'
import { useWidth } from '@/hooks/useWidth'
import { type Block, city } from '@/lib/analytics/city'
import { compact, day, weekday, whole } from '@/lib/analytics/format'
import { type Faces, floor, footprint, iso, prism, shade } from '@/lib/analytics/iso'
import { hueOf, modelName } from '@/lib/analytics/palette'
import { clamp, spaced, sqrt } from '@/lib/analytics/scale'
import { ranked, totalBy } from '@/lib/analytics/slice'
import { t } from '@/lib/i18n'

const HOURS = 24
const TALLEST = 9
const INSET = 0.14
// Around the floor: the first day to its left, the hours to its right and below, the peak above.
const ROOM = { left: 32, right: 16, above: 32, below: 18 }
const PEAK = { reach: 90, text: 12, line: 18 }
// How far down each name along an edge is from the one before.
const APART = { days: 26, hours: 11 }

const clock = (hour: number) => `${String(hour).padStart(2, '0')}h`

/**
 * Every hour of work as a tower on a floor of days by hours: how tall, how much it spent; its
 * colour, the model that spent most. Weekends lie in a darker strip; the tallest tower is named.
 */
export const City = memo(function City({ data, days, models }: { data: Analytics; days: number[]; models: Map<string, string> }) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const { held, show, hide } = useHover<Block>()
  const scene = useMemo(() => {
    const blocks = city(data, days)
    const span = Math.max(1, days.length)
    const room = footprint(span, HOURS)
    const scale = Math.max(1, Math.min((width - ROOM.left - ROOM.right) / room.width, 30))
    const most = Math.max(1, ...blocks.map(({ tokens }) => tokens))
    const rise = sqrt([0, most], [0.12, TALLEST])
    // Framed on what stands, not on the tallest a tower could be: the room above is the peak's.
    const left = ROOM.left + HOURS * footprint(0, 1).width * scale
    const above = Math.max(0, ...blocks.map((block) => -iso(scale).at(block.day + 1, block.hour + 1, rise(block.tokens))[1]))
    const projection = iso(scale, [left, ROOM.above + above])
    const { at } = projection
    const towers = new Map(blocks.map((block) => [block, prism(projection, block.day + INSET, block.hour + INSET, 1 - 2 * INSET, 1 - 2 * INSET, 0, rise(block.tokens))]))
    const peak = blocks.reduce<Block | undefined>((best, block) => (!best || block.tokens > best.tokens ? block : best), undefined)
    const [peakX, peakY] = peak ? at(peak.day + 0.5, peak.hour + 0.5, rise(peak.tokens)) : [0, 0]
    const label = (x: number, y: number, dx: number, dy: number) => {
      const [px, py] = at(x, y)
      return { x: px + dx, y: py + dy }
    }
    const named = days.map((at, slot) => ({ at, slot })).filter(spaced(({ slot }) => at(slot, HOURS)[1], APART.days))
    const hours = [0, 6, 12, 18, 23].filter(spaced((hour) => at(span, hour)[1], APART.hours))
    const drawing = (
      <>
        <polygon points={floor(projection, 0, 0, span, HOURS)} fill="var(--foreground)" fillOpacity={0.025} stroke="var(--border)" />
        {days.map((at, slot) =>
          weekday(new Date(at * 1000)) >= 5 ? <polygon key={at} points={floor(projection, slot, 0, 1, HOURS)} fill="var(--foreground)" fillOpacity={0.045} /> : null,
        )}
        {[6, 12, 18].map((hour) => (
          <polyline key={hour} points={`${at(0, hour).join(',')} ${at(span, hour).join(',')}`} fill="none" stroke="var(--border)" strokeOpacity={0.7} />
        ))}
        {[...towers].map(([block, faces]) => (
          <g key={`${block.day}:${block.hour}`} onPointerMove={(event) => show(block, event)} className="rise-up">
            <Tower faces={faces} hue={hueOf(models, block.model)} />
          </g>
        ))}
        {named.map(({ at, slot }) => (
          <text key={at} {...label(slot + 0.5, HOURS, -6, 14)} textAnchor="end" className="fill-muted-foreground text-[0.625rem]">
            {day(at)}
          </text>
        ))}
        {hours.map((hour) => (
          <text key={hour} {...label(span, hour + 0.5, 6, 12)} className="fill-muted-foreground text-[0.625rem] tabular-nums">
            {clock(hour)}
          </text>
        ))}
        {peak && (
          <g className="pointer-events-none">
            <line x1={peakX} y1={peakY} x2={peakX} y2={PEAK.line} stroke="var(--primary)" />
            <text x={clamp(peakX, PEAK.reach, width - PEAK.reach)} y={PEAK.text} textAnchor="middle" className="fill-primary font-mono text-[0.6875rem] font-semibold" style={{ paintOrder: 'stroke', stroke: 'var(--card)', strokeWidth: 3 }}>
              {t('analytics.peak', { when: `${day(peak.at)} ${clock(peak.hour)}`, value: compact(peak.tokens) })}
            </text>
          </g>
        )}
      </>
    )
    const table = {
      head: [t('analytics.day'), t('analytics.hour'), t('analytics.tile.tokens'), t('analytics.calls'), t('analytics.model')],
      rows: blocks.toSorted((one, other) => one.at - other.at).map((block) => [day(block.at), clock(block.hour), block.tokens, block.calls, modelName(block.model)]),
    }
    return { blocks, towers, drawing, table, height: ROOM.above + above + room.height * scale + ROOM.below }
  }, [data, days, models, width, show])
  const used = ranked(totalBy(data.tokens, ({ model }) => model, ({ tokens }) => tokens.output))
  const lit = held?.item
  const litFaces = lit && scene.towers.get(lit)
  return (
    <Panel chapter={1} title={t('analytics.city')} table={scene.table}>
      <Legend items={used.map((model) => ({ label: modelName(model), colour: hueOf(models, model) }))} />
      <div ref={ref}>
        {scene.blocks.length === 0 ? (
          <Empty />
        ) : (
          <Chart>
            <svg role="img" aria-label={t('analytics.city')} width={width} height={scene.height} className="block overflow-visible" onPointerLeave={hide}>
              {scene.drawing}
              {lit && litFaces && (
                <Spotlight width={width} height={scene.height}>
                  <Tower faces={litFaces} hue={hueOf(models, lit.model)} top="var(--foreground)" />
                </Spotlight>
              )}
            </svg>
            {lit && held && (
              <Readout
                at={held}
                width={width}
                title={`${day(lit.at)} · ${clock(lit.hour)}`}
                lines={[
                  { value: compact(lit.tokens), label: t('analytics.tile.tokens') },
                  ...[...lit.byModel].sort(([, one], [, other]) => other - one).map(([model, spent]) => ({ value: compact(spent), label: modelName(model), colour: hueOf(models, model) })),
                  { value: whole(lit.calls), label: t('analytics.calls') },
                ]}
              />
            )}
          </Chart>
        )}
      </div>
    </Panel>
  )
})

function Tower({ faces, hue, top = hue }: { faces: Faces; hue: string; top?: string }) {
  return (
    <>
      <polygon points={faces.left} style={{ fill: shade(hue, 30) }} />
      <polygon points={faces.right} style={{ fill: shade(hue, 55) }} />
      <polygon points={faces.top} style={{ fill: top }} />
    </>
  )
}
