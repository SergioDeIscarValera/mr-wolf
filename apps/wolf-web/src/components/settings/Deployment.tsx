import { useState } from 'react'
import { type Asking, Confirm } from '@/components/Confirm'
import { Failure } from '@/components/Failure'
import { Section } from '@/components/health/Gauges'
import { Levels } from '@/components/settings/Levels'
import { Limit } from '@/components/settings/Limit'
import { Spinner } from '@/components/Spinner'
import { Button } from '@/components/ui/button'
import type { Options, UsageStatus } from '@/contracts.gen'
import { useSettings } from '@/hooks/useSettings'
import { t } from '@/lib/i18n'

interface Props {
  options?: Options
  usage?: UsageStatus
}

/** What the administrator sets of the deployment. Each thing applies as it is set. */
export function Deployment({ options, usage }: Props) {
  const { settings, error, change, reset } = useSettings()
  const [asking, setAsking] = useState<Asking>()
  const askReset = () =>
    setAsking({ title: t('settings.reset.title'), body: t('settings.reset.body'), action: t('settings.reset'), onConfirm: () => void reset() })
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
          <Section title={t('settings.levels')}>
            <Levels settings={settings} options={options} onChange={(next) => void change(next)} />
          </Section>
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
