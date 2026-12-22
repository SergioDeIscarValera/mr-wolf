import { useEffect, useState } from 'react'
import { Mark } from '@/components/SessionLink'
import type { Project, SessionInfo } from '@/contracts.gen'
import { unread } from '@/lib/attention'
import { t } from '@/lib/i18n'
import { ago } from '@/lib/time'
import { cn } from '@/lib/utils'

const SHOWN = 5
const MINUTE_MS = 60_000

interface Props {
  projects: Project[]
  /** Every open session, the last one touched first. */
  sessions: SessionInfo[]
  onSelect: (id: string) => void
}

/** The sessions touched last, to go on with one without looking for it among the projects. */
export function Recent({ projects, sessions, onSelect }: Props) {
  const [now, setNow] = useState(() => Date.now() / 1000)
  useEffect(() => {
    const ticking = setInterval(() => setNow(Date.now() / 1000), MINUTE_MS)
    return () => clearInterval(ticking)
  }, [])
  const working = new Set(projects.filter(({ archived }) => !archived).map(({ name }) => name))
  const recent = sessions.filter(({ project, archived }) => !archived && project !== null && working.has(project)).slice(0, SHOWN)
  if (recent.length === 0) return null
  return (
    <section aria-label={t('recent.title')} className="mt-8 text-left">
      <h2 className="px-3 pb-1.5 text-xs text-muted-foreground">{t('recent.title')}</h2>
      <ul className="overflow-hidden rounded-lg border bg-card">
        {recent.map((session) => (
          <li key={session.id} className="border-b last:border-b-0">
            <button
              className="flex w-full items-center gap-2.5 px-3 py-2 text-left outline-none hover:bg-accent focus-visible:bg-accent pointer-coarse:py-2.5"
              onClick={() => onSelect(session.id)}
            >
              <Mark session={session} unread={unread(session, false)} />
              <span className="min-w-0 flex-1">
                <span className={cn('block truncate', unread(session, false) && 'font-medium')}>
                  {session.title ?? t('side.session.new')}
                </span>
                <span className="block truncate text-xs text-muted-foreground">{session.project}</span>
              </span>
              <span className="shrink-0 text-xs text-muted-foreground">{ago(session.active_at ?? 0, now)}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
