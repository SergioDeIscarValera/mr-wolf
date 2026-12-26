import { memo } from 'react'
import type { Analytics } from '@/contracts.gen'
import { Chart, Readout } from '@/components/analytics/Hover'
import { Empty, Legend, Panel } from '@/components/analytics/Panel'
import { Initials } from '@/components/people/Initials'
import { useHover } from '@/hooks/useHover'
import { nameOf, usePeople } from '@/hooks/usePeople'
import { useWidth } from '@/hooks/useWidth'
import { compact, percent, whole } from '@/lib/analytics/format'
import { hueOf, modelName } from '@/lib/analytics/palette'
import { groupBy, ranked, tokenSum, totalBy } from '@/lib/analytics/slice'
import { t } from '@/lib/i18n'
import { lasted } from '@/lib/time'
import { cn } from '@/lib/utils'

/**
 * Who spends the tokens, the one that spends most first: how long the bar, how many against them;
 * its pieces, on which models. Beside it, the share of everything this deployment spent.
 */
export const Crew = memo(function Crew({ data, models }: { data: Analytics; models: Map<string, string> }) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const { held, drawing } = useHover()
  const { person } = usePeople()
  const spent = totalBy(data.tokens, ({ person = '' }) => person, ({ tokens }) => tokenSum(tokens))
  const output = totalBy(data.tokens, ({ person = '' }) => person, ({ tokens }) => tokens.output)
  const turns = groupBy(data.turns, ({ person = '' }) => person)
  const rows = groupBy(data.tokens, ({ person = '' }) => person)
  const total = [...spent.values()].reduce((sum, tokens) => sum + tokens, 0)
  const most = Math.max(1, ...spent.values())
  const crew = ranked(spent).map((id) => {
    const layers = totalBy(rows.get(id) ?? [], ({ model }) => model, ({ tokens }) => tokenSum(tokens))
    const own = turns.get(id) ?? []
    return {
      id,
      person: person(id),
      tokens: spent.get(id) ?? 0,
      output: output.get(id) ?? 0,
      turns: own.length,
      seconds: own.reduce((sum, { seconds }) => sum + seconds, 0),
      layers: ranked(layers).map((model) => ({ model, tokens: layers.get(model) ?? 0 })),
    }
  })
  const used = ranked(totalBy(data.tokens, ({ model }) => model, ({ tokens }) => tokenSum(tokens)))
  const shareOf = (tokens: number) => percent(total ? tokens / total : 0)
  const table = {
    head: [t('analytics.person'), t('analytics.tile.tokens'), t('analytics.share'), t('analytics.output'), t('analytics.turns'), t('analytics.tile.time')],
    rows: crew.map((one) => [nameOf(one.person), one.tokens, shareOf(one.tokens), one.output, one.turns, lasted(one.seconds)]),
  }
  const lit = held && crew.find(({ id }) => id === held.mark)
  return (
    <Panel chapter={10} title={t('analytics.crew')} table={table}>
      <Legend items={used.map((model) => ({ label: modelName(model), colour: hueOf(models, model) }))} />
      <div ref={ref}>
        {crew.length === 0 ? (
          <Empty />
        ) : (
          <Chart>
            <ol aria-label={t('analytics.crew')} {...drawing}>
              {crew.map((one) => (
                <li key={one.id} data-mark={one.id} className={cn('py-2 transition-opacity duration-150', lit && lit !== one && 'opacity-40')}>
                  <p className="mb-1.5 flex items-center gap-2 text-xs">
                    <Initials person={one.person} />
                    <span className="min-w-0 flex-1 truncate font-medium">{nameOf(one.person)}</span>
                    <span className="font-semibold tabular-nums">{compact(one.tokens)}</span>
                    <span className="w-11 text-right text-muted-foreground tabular-nums">{shareOf(one.tokens)}</span>
                  </p>
                  <div className="flex h-3 gap-0.5 overflow-hidden rounded-r" style={{ width: `max(4px, ${(100 * one.tokens) / most}%)` }}>
                    {one.layers.map(({ model, tokens }) => (
                      <span key={model} style={{ background: hueOf(models, model), flex: `${tokens} 0 0` }} />
                    ))}
                  </div>
                </li>
              ))}
            </ol>
            {lit && held && (
              <Readout
                at={held}
                width={width}
                title={nameOf(lit.person)}
                lines={[
                  { value: compact(lit.tokens), label: t('analytics.tile.tokens') },
                  ...lit.layers.map(({ model, tokens }) => ({
                    value: percent(lit.tokens ? tokens / lit.tokens : 0),
                    label: modelName(model),
                    colour: hueOf(models, model),
                  })),
                  { value: compact(lit.output), label: t('analytics.output') },
                  { value: whole(lit.turns), label: t('analytics.turns') },
                  { value: lasted(lit.seconds), label: t('analytics.tile.time') },
                ]}
              />
            )}
          </Chart>
        )}
      </div>
    </Panel>
  )
})
