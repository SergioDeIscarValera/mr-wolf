import { Choices } from '@/components/Choices'
import { Pick } from '@/components/settings/Pick'
import { Setting } from '@/components/settings/Setting'
import type { DeploymentSettings, Level, Options, SettingsChange } from '@/contracts.gen'
import { said, t } from '@/lib/i18n'
import { effortName, modelName, nearest } from '@/lib/options'

interface Props {
  settings: DeploymentSettings
  options?: Options
  onChange: (change: SettingsChange) => void
}

const nameOf = (level: string) => said(`level.${level}`) ?? level

/** The model and the effort behind each level of a chat, and the level a new session starts on. */
export function Levels({ settings: { levels, model, effort }, options, onChange }: Props) {
  // A level is a model and an effort: one that takes none has no place in it.
  const models = options?.models.filter(({ efforts }) => efforts?.length) ?? []
  const effortsOf = (id: string) => models.find((one) => one.id === id)?.efforts ?? []
  const start = levels.find((level) => level.model === model && level.effort === effort)
  const set = (level: Level, wanted: Partial<Level>) => {
    const { model, effort } = { ...level, ...wanted }
    const next = { ...level, model, effort: nearest(effortsOf(model), effort) }
    onChange({
      levels: levels.map((one) => (one === level ? next : one)),
      // Whoever starts on a level starts on what it is now.
      ...(level === start && { model: next.model, effort: next.effort }),
    })
  }
  return (
    <>
      {levels.map((level) => (
        <div key={level.name} role="group" aria-label={nameOf(level.name)} className="flex flex-wrap items-center gap-x-3 gap-y-2 border-t py-3">
          <h4 className="w-12 text-sm font-medium">{nameOf(level.name)}</h4>
          <div className="grid min-w-0 flex-1 basis-60 grid-cols-[2fr_3fr] gap-2 *:w-full sm:max-w-sm">
            <Pick
              label={t('thinking.model')}
              options={models.map(({ id }) => id)}
              chosen={level.model}
              says={(id) => modelName(options, id) ?? id}
              onChoose={(model) => set(level, { model })}
            />
            <Pick
              label={t('thinking.effort')}
              options={effortsOf(level.model)}
              chosen={level.effort}
              says={(effort) => t('settings.levels.effort', { effort: effortName(effort).toLowerCase() })}
              onChoose={(effort) => set(level, { effort })}
            />
          </div>
        </div>
      ))}
      <Setting
        title={t('settings.start')}
        hint={
          !start &&
          t('settings.start.other', { model: modelName(options, model) || t('settings.start.default'), effort: effortName(effort).toLowerCase() })
        }
        control={
          <Choices
            label={t('settings.start')}
            options={levels.map(({ name }) => name)}
            chosen={start?.name}
            says={nameOf}
            onChoose={(name) => {
              const level = levels.find((one) => one.name === name)
              if (level) onChange({ model: level.model, effort: level.effort })
            }}
          />
        }
      />
    </>
  )
}
