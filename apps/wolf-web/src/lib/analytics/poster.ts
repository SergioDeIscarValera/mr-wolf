import type { Analytics } from '@/contracts.gen'
import { type Block, city } from '@/lib/analytics/city'
import { compact, percent, span, whole } from '@/lib/analytics/format'
import { hueOf, modelName } from '@/lib/analytics/palette'
import { type Range, ranked, tokenSum, totalBy } from '@/lib/analytics/slice'
import { totals } from '@/lib/analytics/totals'
import { t } from '@/lib/i18n'
import { lasted } from '@/lib/time'

const MODELS = 4

export interface Shown {
  data: Analytics
  days: number[]
  models: Map<string, string>
  range: Range
}

export interface Poster {
  period: string
  dates: string
  tokens: string
  cached: string
  facts: { label: string; value: string }[]
  models: { name: string; share: string; hue: string }[]
  days: number[]
  towers: { block: Block; hue: string }[]
}

/** What the picture of a slice says. It is made for strangers: no project and no person is in it. */
export function posterOf({ data, days, models, range }: Shown): Poster {
  const total = totals(data)
  const spent = totalBy(data.tokens, ({ model }) => model, ({ tokens }) => tokenSum(tokens))
  return {
    period: t(`analytics.poster.${range}`),
    dates: span(days[0], days[days.length - 1]),
    tokens: compact(total.tokens),
    cached: t('analytics.tile.tokens.detail', { share: percent(total.tokens ? total.cached / total.tokens : 0) }),
    facts: [
      { label: t('analytics.tile.time'), value: lasted(total.seconds) },
      { label: t('analytics.tile.turns'), value: whole(total.turns) },
      { label: t('analytics.tile.commits'), value: whole(total.commits) },
      { label: t('analytics.added'), value: compact(total.added) },
      { label: t('analytics.tile.pulls'), value: whole(total.pulls) },
      { label: t('analytics.tile.files'), value: whole(total.files) },
    ],
    models: ranked(spent)
      .slice(0, MODELS)
      .map((model) => ({ name: modelName(model), share: percent((spent.get(model) ?? 0) / (total.tokens || 1)), hue: hueOf(models, model) })),
    days,
    towers: city(data, days).map((block) => ({ block, hue: hueOf(models, block.model) })),
  }
}
