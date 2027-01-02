import { Icon } from '@/components/Icon'
import type { SessionInfo } from '@/contracts.gen'
import { needy } from '@/lib/control'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

interface Props {
  sessions: SessionInfo[]
  shown: string
  onNext: (id: string) => void
}

/** How many of the others need the person, and the way to the first. It is there only while somebody does. */
export function Next({ sessions, shown, onNext }: Props) {
  const needing = needy(sessions, shown)
  const next = needing.at(0)
  return (
    <span role="status" className="flex">
      {next && (
        <button
          aria-label={t('control.next', { count: needing.length })}
          title={t('control.next', { count: needing.length })}
          className={cn(
            'mr-1 flex h-7 items-center gap-1 rounded-md border px-2 group-data-beside/control:mr-0 text-xs font-semibold tabular-nums outline-none focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:h-9',
            next.waiting ? 'border-warning bg-warning text-background hover:bg-warning/85' : 'hover:bg-accent',
          )}
          onClick={() => onNext(next.id)}
        >
          {needing.length}
          <Icon name="arrow_forward" className="text-[1rem]!" />
        </button>
      )}
    </span>
  )
}
