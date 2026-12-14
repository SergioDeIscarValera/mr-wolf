import { Icon } from '@/components/Icon'
import type { Finding } from '@/lib/health/findings'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

/** What is wrong with the machine now, worst first, or that nothing is. */
export function Findings({ found, onEnd }: { found: Finding[]; onEnd: (session: string) => void }) {
  if (found.length === 0)
    return (
      <p role="status" className="flex items-center gap-2 rounded-xl border bg-card px-4 py-3 text-sm">
        <Icon name="check_circle" className="text-primary" />
        {t('health.quiet')}
      </p>
    )
  return (
    <ul role="status" className="space-y-2">
      {found.map(({ level, key, values, session }) => (
        <li
          key={`${key}${session ?? values.path ?? ''}`}
          className={cn(
            'flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl border px-4 py-2.5 text-sm sm:flex-nowrap',
            level === 'critical' ? 'border-destructive/50 bg-destructive/10' : 'border-warning/40 bg-warning/10',
          )}
        >
          <Icon name={level === 'critical' ? 'error' : 'warning'} className={level === 'critical' ? 'text-destructive' : 'text-warning'} />
          <span className="min-w-0 flex-1 basis-[calc(100%-2rem)] sm:basis-auto">{t(key, values)}</span>
          {session && (
            <button
              className="ml-8 shrink-0 rounded-md border px-2.5 py-1 text-xs sm:ml-0 outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
              onClick={() => onEnd(session)}
            >
              {t('health.end')}
            </button>
          )}
        </li>
      ))}
    </ul>
  )
}
