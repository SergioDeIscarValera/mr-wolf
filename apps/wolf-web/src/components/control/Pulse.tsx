import { useMemo } from 'react'
import { Icon } from '@/components/Icon'
import type { SessionInfo } from '@/contracts.gen'
import { useMachine } from '@/hooks/useMachine'
import { findings } from '@/lib/health/findings'
import { TONES } from '@/lib/health/format'
import type { Measures } from '@/lib/health/measures'
import { vitals } from '@/lib/health/vitals'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

// A glance needs no more, and each reading costs the machine it tells of.
const GLANCE_S = 5
const GLANCE: (keyof Measures)[] = ['cpu', 'memory', 'gpu', 'heat']

/** The health of the machine, grey until something is wrong with it: then what it is. A press leads to the rest. */
export function Pulse({ sessions, onOpen }: { sessions: SessionInfo[]; onOpen: () => void }) {
  const { reading, history } = useMachine(GLANCE_S)
  const worst = useMemo(() => (reading ? findings(reading, sessions).at(0) : undefined), [reading, sessions])
  const said = worst && t(worst.key, worst.values)
  const alarm = worst && TONES[worst.level].text
  return (
    <button
      aria-label={t('control.health')}
      title={said ?? t('control.health')}
      className="flex h-9 min-w-9 items-center justify-center gap-4 rounded-lg px-2 text-xs text-muted-foreground outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring group-data-beside/control:flex-1 group-data-beside/control:justify-start"
      onClick={onOpen}
    >
      <Icon name="monitor_heart" className={cn('text-[1.125rem]!', alarm)} />
      {reading &&
        vitals(reading, history)
          .filter(({ measure }) => GLANCE.includes(measure))
          .map(({ measure, label, value, detail, tone }) => (
            <span key={measure} title={`${label}: ${detail}`} className="hidden items-baseline gap-1.5 group-data-wide/control:flex">
              <span className="text-[0.65rem]">{t(`control.health.${measure as 'cpu' | 'memory' | 'gpu' | 'heat'}`)}</span>
              <span className={cn('min-w-8 text-left font-mono tabular-nums', tone !== 'calm' && TONES[tone].text)}>{value}</span>
            </span>
          ))}
      {/* At the foot of the cards, where there is room to read it and nothing moves for it. */}
      {said && (
        <span className={cn('absolute inset-x-0 bottom-0 hidden truncate border-t bg-background px-4 py-2.5 text-left group-data-wide/control:block', alarm)}>
          {said}
        </span>
      )}
    </button>
  )
}
