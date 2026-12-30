import { Pick } from '@/components/settings/Pick'
import type { Effort, Options } from '@/contracts.gen'
import { t } from '@/lib/i18n'
import { effortName, modelName, nearest } from '@/lib/options'

interface Props {
  name: string
  model: string
  effort: Effort
  options?: Options
  onChange: (model: string, effort: Effort) => void
}

/** Who does a kind of work: a model and how much it thinks. One that takes no effort has no place here. */
export function Mind({ name, model, effort, options, onChange }: Props) {
  const models = options?.models.filter(({ efforts }) => efforts?.length) ?? []
  const effortsOf = (id: string) => models.find((one) => one.id === id)?.efforts ?? []
  return (
    <div role="group" aria-label={name} className="flex flex-wrap items-center gap-x-3 gap-y-2 border-t py-3">
      <h4 className="w-16 text-sm font-medium">{name}</h4>
      <div className="grid min-w-0 flex-1 basis-60 grid-cols-[2fr_3fr] gap-2 *:w-full sm:max-w-sm">
        <Pick
          label={t('thinking.model')}
          options={models.map(({ id }) => id)}
          chosen={model}
          says={(id) => modelName(options, id) ?? id}
          onChoose={(next) => onChange(next, nearest(effortsOf(next), effort))}
        />
        <Pick
          label={t('thinking.effort')}
          options={effortsOf(model)}
          chosen={effort}
          says={(one) => t('settings.levels.effort', { effort: effortName(one).toLowerCase() })}
          onChoose={(next) => onChange(model, next)}
        />
      </div>
    </div>
  )
}
