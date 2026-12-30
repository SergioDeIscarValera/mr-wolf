import { Failure } from '@/components/Failure'
import { Meter } from '@/components/health/Gauges'
import { Toggle } from '@/components/settings/Setting'
import { Button } from '@/components/ui/button'
import type { SpeechAbility } from '@/contracts.gen'
import { t } from '@/lib/i18n'

interface Props {
  title: string
  ability: SpeechAbility
  onChange: (on: boolean) => void
}

/** Hearing or speaking, turned on and off, and how the model it takes is. */
export function Voice({ title, ability: { on, state, megabytes, fetched }, onChange }: Props) {
  return (
    <Toggle title={title} hint={state === 'absent' && t('settings.model.size', { megabytes })} on={on} onChange={onChange}>
      {on && state === 'fetching' && (
        <div className="space-y-1.5" role="status">
          <Meter value={fetched} label={t('settings.model.fetching')} />
          <p className="text-xs text-muted-foreground">
            {t('settings.model.so.far', { here: Math.round(fetched * megabytes), megabytes })}
          </p>
        </div>
      )}
      {on && state === 'failed' && (
        <div className="flex flex-wrap items-center gap-3">
          <Failure>{t('settings.model.failed')}</Failure>
          <Button size="sm" variant="outline" onClick={() => onChange(true)}>
            {t('settings.model.again')}
          </Button>
        </div>
      )}
    </Toggle>
  )
}
