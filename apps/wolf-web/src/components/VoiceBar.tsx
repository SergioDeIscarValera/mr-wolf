import { type ComponentProps, useState } from 'react'
import { Elapsed } from '@/components/Elapsed'
import { Icon } from '@/components/Icon'
import { Spinner } from '@/components/Spinner'
import { Button } from '@/components/ui/button'
import { Wave } from '@/components/Wave'
import type { Phase } from '@/hooks/useDictation'
import { t } from '@/lib/i18n'

interface Props extends ComponentProps<typeof Wave> {
  phase: Phase
  onCancel: () => void
  /** The person is done: what they said is sent, or left written to read over. */
  onFinish: (send: boolean) => void
}

/** What the message has under it while the person speaks it. */
export function VoiceBar({ phase, levelRef, onCancel, onFinish }: Props) {
  const listening = phase === 'listening'
  return (
    <div role="group" aria-label={t('voice.listening')} className="flex items-center gap-2 p-2 pt-1">
      <Button size="icon" variant="ghost" title={t('voice.cancel')} aria-label={t('voice.cancel')} onClick={onCancel}>
        <Icon name="close" className="text-[1.125rem]!" />
      </Button>
      <Wave levelRef={levelRef} />
      <span className="min-w-10 text-right text-xs text-muted-foreground">
        {listening ? <Since /> : <Spinner className="ml-auto" />}
      </span>
      <Button
        size="icon"
        variant="secondary"
        title={t('voice.keep')}
        aria-label={t('voice.keep')}
        disabled={!listening}
        onClick={() => onFinish(false)}
      >
        <Icon name="check" className="text-[1.125rem]!" />
      </Button>
      <Button size="icon" title={t('voice.send')} aria-label={t('voice.send')} disabled={!listening} onClick={() => onFinish(true)}>
        <Icon name="arrow_upward" className="text-[1.125rem]!" />
      </Button>
    </div>
  )
}

function Since() {
  const [since] = useState(() => Date.now() / 1000)
  return <Elapsed since={since} />
}
