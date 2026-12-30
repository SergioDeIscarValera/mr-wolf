import { Choices } from '@/components/Choices'
import { Mind } from '@/components/settings/Mind'
import { Setting } from '@/components/settings/Setting'
import type { DeploymentSettings, Level, Options, SettingsChange } from '@/contracts.gen'
import { said, t } from '@/lib/i18n'
import { effortName, modelName } from '@/lib/options'

interface Props {
  settings: DeploymentSettings
  options?: Options
  onChange: (change: SettingsChange) => void
}

const nameOf = (level: string) => said(`level.${level}`) ?? level

/** The model and the effort behind each level of a chat and behind the calls, and the level a new session starts on. */
export function Levels({ settings, options, onChange }: Props) {
  const { levels, model, effort } = settings
  const start = levels.find((level) => level.model === model && level.effort === effort)
  const set = (level: Level, next: Level) => {
    onChange({
      levels: levels.map((one) => (one === level ? next : one)),
      // Whoever starts on a level starts on what it is now.
      ...(level === start && { model: next.model, effort: next.effort }),
    })
  }
  return (
    <>
      {levels.map((level) => (
        <Mind
          key={level.name}
          name={nameOf(level.name)}
          model={level.model}
          effort={level.effort}
          options={options}
          onChange={(model, effort) => set(level, { ...level, model, effort })}
        />
      ))}
      {settings.calls && settings.hears.on && settings.speaks.on && (
        <Mind
          name={t('settings.calls')}
          model={settings.call_model}
          effort={settings.call_effort}
          options={options}
          onChange={(call_model, call_effort) => onChange({ call_model, call_effort })}
        />
      )}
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
