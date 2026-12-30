import { useState } from 'react'
import { Choices } from '@/components/Choices'
import { type Asking, Confirm } from '@/components/Confirm'
import { Failure } from '@/components/Failure'
import { Section } from '@/components/health/Gauges'
import { Levels } from '@/components/settings/Levels'
import { Limit } from '@/components/settings/Limit'
import { Pick } from '@/components/settings/Pick'
import { Setting, Toggle } from '@/components/settings/Setting'
import { Voice } from '@/components/settings/Voice'
import { Spinner } from '@/components/Spinner'
import { Button } from '@/components/ui/button'
import type { Options, UsageStatus } from '@/contracts.gen'
import { useSettings } from '@/hooks/useSettings'
import { language, t } from '@/lib/i18n'

interface Props {
  options?: Options
  usage?: UsageStatus
}

const PERMISSIONS = ['auto', 'ask'] as const
const MINUTE = 60
const KEPT = [MINUTE, 5 * MINUTE, 15 * MINUTE, 60 * MINUTE]

const minutes = (seconds: number) =>
  new Intl.NumberFormat(language(), { style: 'unit', unit: 'minute', unitDisplay: 'long', maximumFractionDigits: 1 }).format(seconds / MINUTE)

/** What the administrator sets of the deployment. Each thing applies as it is set. */
export function Deployment({ options, usage }: Props) {
  const { settings, error, change, reset } = useSettings()
  const [asking, setAsking] = useState<Asking>()
  const askReset = () =>
    setAsking({ title: t('settings.reset.title'), body: t('settings.reset.body'), action: t('settings.reset'), onConfirm: () => void reset() })
  const setTerminal = (terminal: boolean) =>
    terminal
      ? void change({ terminal })
      : setAsking({
          title: t('settings.terminal.title'),
          body: t('settings.terminal.body'),
          action: t('settings.terminal.off'),
          onConfirm: () => void change({ terminal }),
        })
  const voiced = Boolean(settings?.hears.on && settings.speaks.on)
  return (
    <>
      {error && (
        <div className="sticky top-2 z-10 rounded-lg bg-background">
          <Failure>{error.message}</Failure>
        </div>
      )}
      {!settings ? (
        !error && <Spinner className="mx-auto mt-16 size-6" />
      ) : (
        <>
          <Section title={t('settings.limits')}>
            <div className="grid gap-x-8 gap-y-5 lg:grid-cols-2">
              {Object.entries(settings.limits).map(([name, window]) => (
                <Limit key={name} name={name} window={window} usage={usage} onChange={(next) => change({ limits: { [name]: next } })} />
              ))}
            </div>
          </Section>
          <div className="grid items-start gap-4 lg:grid-cols-2">
            {/* No anchor of the scroll: the row of the calls comes and goes above the switch that brings it. */}
            <Section title={t('settings.levels')} className="[overflow-anchor:none]">
              <Levels settings={settings} options={options} onChange={(next) => void change(next)} />
            </Section>
            <div className="space-y-4">
              <Section title={t('settings.voice')}>
                <Voice title={t('settings.hears')} ability={settings.hears} onChange={(hears) => void change({ hears })} />
                <Voice title={t('settings.speaks')} ability={settings.speaks} onChange={(speaks) => void change({ speaks })} />
                <Toggle
                  title={t('settings.calls')}
                  hint={!voiced && t('settings.calls.needs')}
                  on={settings.calls && voiced}
                  disabled={!voiced}
                  onChange={(calls) => void change({ calls })}
                />
              </Section>
              <Section title={t('settings.sessions')}>
                {options?.browsers && options.browsers.length > 1 && (
                  <Setting
                    title={t('settings.browser')}
                    control={
                      <Pick
                        label={t('settings.browser')}
                        options={options.browsers}
                        chosen={settings.browser}
                        says={(name) => name}
                        onChoose={(browser) => void change({ browser })}
                      />
                    }
                  />
                )}
                <Setting
                  title={t('settings.permissions')}
                  control={
                    <Choices
                      label={t('settings.permissions')}
                      options={PERMISSIONS}
                      chosen={settings.permissions}
                      says={(one) => t(`settings.permissions.${one}`)}
                      onChoose={(permissions) => void change({ permissions })}
                    />
                  }
                />
                <Toggle title={t('settings.terminal')} on={settings.terminal} onChange={setTerminal} />
                <Toggle title={t('settings.coauthor')} on={settings.coauthor} onChange={(coauthor) => void change({ coauthor })} />
                <Setting
                  title={t('settings.idle')}
                  control={
                    <Pick
                      label={t('settings.idle')}
                      options={KEPT}
                      chosen={settings.idle_seconds}
                      says={minutes}
                      onChoose={(idle_seconds) => void change({ idle_seconds })}
                    />
                  }
                />
              </Section>
            </div>
          </div>
          {/* Last, so that nothing moves under the finger when the first change brings it. */}
          {settings.changed && (
            <Button size="sm" variant="outline" className="ml-auto flex" onClick={askReset}>
              {t('settings.reset')}
            </Button>
          )}
        </>
      )}
      <Confirm asking={asking} onDone={() => setAsking(undefined)} />
    </>
  )
}
