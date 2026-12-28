import { Icon } from '@/components/Icon'
import { Meter, Section } from '@/components/health/Gauges'
import type { SessionInfo, SessionLoad } from '@/contracts.gen'
import { nameOf, usePeople } from '@/hooks/usePeople'
import { bytes, share } from '@/lib/health/format'
import { t } from '@/lib/i18n'
import { placeOf } from '@/lib/place'
import { cn } from '@/lib/utils'

interface Props {
  loads: SessionLoad[]
  sessions: SessionInfo[]
  cores: number
  onSelect: (id: string) => void
  onEnd: (id: string) => void
}

/** What each session's processes take together, the busiest first: a render counts for the session that started it. */
export function Sessions({ loads, sessions, cores, onSelect, onEnd }: Props) {
  const { person } = usePeople()
  const known = new Map(sessions.map((session) => [session.id, session]))
  return (
    <Section title={t('health.sessions')} aside={t('health.sessions.count', { count: loads.length })} className="lg:col-span-2">
      {loads.length === 0 ? (
        <p className="py-6 text-center text-xs text-muted-foreground">{t('health.sessions.none')}</p>
      ) : (
        <>
        <p aria-hidden className="flex justify-end gap-x-4 pr-11 text-right text-[0.7rem] text-muted-foreground">
          <span className="w-10">{t('health.cpu')}</span>
          <span className="w-14">{t('health.memory')}</span>
          <span className="w-8">{t('health.gpu')}</span>
        </p>
        <ul className="divide-y [overflow-anchor:none]">
          {loads.map((load) => {
            const session = known.get(load.session)
            const busy = session?.state === 'busy'
            // Of somebody else, who does not share it: seen here, as the machine is one, and no more.
            const other = !session && load.owner ? t('health.sessions.other', { name: nameOf(person(load.owner)) }) : undefined
            return (
              <li key={load.session} className="flex flex-wrap items-center justify-end gap-x-3 gap-y-1 py-2.5 sm:flex-nowrap">
                <button
                  className="min-w-0 flex-1 basis-full text-left sm:basis-auto outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-default"
                  disabled={!session}
                  onClick={() => onSelect(load.session)}
                >
                  <span className="flex items-center gap-2">
                    <span
                      aria-hidden
                      className={cn('size-2 shrink-0 rounded-full', busy ? 'animate-pulse bg-primary' : session?.background ? 'bg-primary' : session || other ? 'bg-muted-foreground/50' : 'bg-destructive')}
                    />
                    <span className="truncate text-sm font-medium">{session ? (session.title ?? t('side.session.new')) : (other ?? t('health.sessions.closed'))}</span>
                    <span className="shrink-0 truncate text-xs text-muted-foreground">{session ? placeOf(session) : load.session.slice(0, 8)}</span>
                  </span>
                  <span className="mt-1 block truncate font-mono text-[0.7rem] text-muted-foreground">
                    {session?.background && `${t('side.session.background')} · `}
                    {t('health.sessions.detail', { processes: load.processes, busiest: load.busiest })}
                  </span>
                  <Meter value={load.cpu / Math.max(cores, 1)} label={t('health.sessions.cpu.of', { title: session?.title ?? load.session })} className="mt-1.5 h-1" />
                </button>
                <dl className="grid shrink-0 grid-cols-[2.5rem_3.5rem_2rem] gap-x-4 text-right font-mono text-xs tabular-nums">
                  <dt className="sr-only">{t('health.cpu')}</dt>
                  <dd>{share(load.cpu)}</dd>
                  <dt className="sr-only">{t('health.memory')}</dt>
                  <dd>{bytes(load.memory)}</dd>
                  <dt className="sr-only">{t('health.gpu')}</dt>
                  <dd className="text-muted-foreground">{load.gpu === null || load.gpu === undefined ? '—' : share(load.gpu)}</dd>
                </dl>
                {other ? (
                  <span className="size-8 shrink-0" />
                ) : (
                  <button
                    aria-label={t('health.end.of', { title: session?.title ?? load.session })}
                    title={busy ? t('health.end.busy') : t('health.end')}
                    disabled={busy}
                    className="grid size-8 shrink-0 place-items-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-destructive focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-30 disabled:hover:bg-transparent disabled:hover:text-muted-foreground"
                    onClick={() => onEnd(load.session)}
                  >
                    <Icon name="stop_circle" className="text-[1.125rem]!" />
                  </button>
                )}
              </li>
            )
          })}
        </ul>
        </>
      )}
    </Section>
  )
}
