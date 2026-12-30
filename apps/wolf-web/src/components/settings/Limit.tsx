import { useState } from 'react'
import { Choices } from '@/components/Choices'
import { Pace } from '@/components/settings/Pace'
import { Slider } from '@/components/ui/slider'
import type { UsageStatus, WindowLimit } from '@/contracts.gen'
import { useNow } from '@/hooks/useNow'
import { said, t } from '@/lib/i18n'
import { percent } from '@/lib/numbers'
import { allowed, firstHeadStart, free, gone, stretch } from '@/lib/settings/pace'

interface Props {
  name: string
  window: WindowLimit
  usage?: UsageStatus
  /** Settles once it is set, or could not be. */
  onChange: (window: WindowLimit) => Promise<void>
}

const MINUTE_MS = 60_000
const WAYS = ['once', 'paced'] as const
const when = new Intl.DateTimeFormat(undefined, { weekday: 'long', hour: '2-digit', minute: '2-digit' })

/** How much of one window of the account the sessions may spend, and whether it is freed as it goes by. */
export function Limit({ name, window: kept, usage, onChange }: Props) {
  // While a slider moves, and until what it says is set, the drawing goes by it.
  const [moving, setMoving] = useState<WindowLimit>()
  const window = moving ?? kept
  const { limit } = window
  const head = window.head_start ?? undefined
  const set = async (next: WindowLimit) => {
    setMoving(next)
    await onChange(next)
    setMoving((held) => (held === next ? undefined : held))
  }
  const label = said(`settings.window.${name}`) ?? name
  const used = usage?.usage?.windows[name]?.used
  const under = stretch(name, usage)
  const past = gone(under, useNow(MINUTE_MS))
  const now = allowed(window, past ?? 1)
  const over = used !== undefined && used >= now
  const back = over && under ? free(window, used, under) : undefined
  return (
    <div role="group" aria-label={label} className="space-y-5 border-t pt-5 first:border-t-0 first:pt-0 lg:border-t-0 lg:pt-0">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <h4 className="font-medium">{label}</h4>
        {over && (
          <p className="text-xs text-destructive">
            {back ? t('settings.limit.stopped.until', { when: when.format(back * 1000) }) : t('settings.limit.stopped')}
          </p>
        )}
      </div>
      <Pace window={window} stretch={under} gone={past} used={used} over={over} />
      <Measure
        label={t('settings.limit.top')}
        value={limit}
        onMove={(limit) => setMoving({ ...window, limit })}
        onDone={(limit) => void set({ ...window, limit })}
      />
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        {t('settings.limit.spread')}
        <Choices
          label={t('settings.limit.spread')}
          options={WAYS}
          chosen={head === undefined ? 'once' : 'paced'}
          says={(way) => t(`settings.limit.${way}`)}
          onChoose={(way) => void set({ ...window, head_start: way === 'once' ? null : (head ?? firstHeadStart(name)) })}
        />
      </div>
      {head !== undefined && (
        <Measure
          label={t('settings.limit.head')}
          value={limit * head}
          most={limit}
          onMove={(share) => setMoving({ ...window, head_start: share / limit })}
          onDone={(share) => void set({ ...window, head_start: share / limit })}
        />
      )}
    </div>
  )
}

interface MeasureProps {
  label: string
  /** A share of the account, up to `most`. */
  value: number
  most?: number
  onMove: (value: number) => void
  onDone: (value: number) => void
}

function Measure({ label, value, most = 1, onMove, onDone }: MeasureProps) {
  return (
    <div className="space-y-1.5">
      <p className="flex items-baseline justify-between gap-3 text-sm">
        {label}
        <span className="font-semibold tabular-nums">{percent(value)}</span>
      </p>
      <Slider
        aria-label={label}
        aria-valuetext={percent(value)}
        min={1}
        max={Math.round(most * 100)}
        value={[Math.round(value * 100)]}
        onValueChange={([next]) => onMove(next / 100)}
        onValueCommit={([last]) => onDone(last / 100)}
      />
    </div>
  )
}
