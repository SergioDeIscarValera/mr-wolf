import { useMemo, useState } from 'react'
import { Find } from '@/components/Find'
import { Icon } from '@/components/Icon'
import { Mark } from '@/components/SessionLink'
import { Window } from '@/components/Window'
import type { SessionInfo } from '@/contracts.gen'
import { unread } from '@/lib/attention'
import { t } from '@/lib/i18n'
import { alphabet } from '@/lib/order'
import { placeOf } from '@/lib/place'

interface Props {
  /** Every session that can be followed, the last one touched first. */
  sessions: SessionInfo[]
  picked: SessionInfo[]
  onToggle: (id: string) => void
  onClose: () => void
}

/** Which sessions stand on the control page, picked among those of every project. */
export function Picker({ sessions, picked, onToggle, onClose }: Props) {
  const [filter, setFilter] = useState('')
  const groups = useMemo(() => {
    const wanted = filter.trim().toLowerCase()
    const found = sessions.filter((session) => `${placeOf(session)} ${session.title ?? ''}`.toLowerCase().includes(wanted))
    return [...new Set(found.map(placeOf))]
      .sort(alphabet.compare)
      .map((project) => ({ project, sessions: found.filter((session) => placeOf(session) === project) }))
  }, [sessions, filter])
  const held = new Set(picked.map(({ id }) => id))
  return (
    <Window title={t('control.add')} about={t('control.add.about')} onClose={onClose}>
      <Find label={t('control.find')} value={filter} onChange={setFilter} />
      <div className="h-[min(26rem,55vh)] space-y-3 overflow-y-auto">
        {groups.length === 0 && <p className="py-6 text-center text-xs text-muted-foreground">{t('control.none')}</p>}
        {groups.map(({ project, sessions }) => (
          <section key={project} aria-label={project}>
            <h3 className="flex items-center gap-1.5 px-2 pb-1 text-xs text-muted-foreground">
              <Icon name="folder" className="text-[1rem]!" />
              <span className="truncate">{project}</span>
            </h3>
            <ul>
              {sessions.map((session) => (
                <li key={session.id}>
                  <button
                    aria-pressed={held.has(session.id)}
                    className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left outline-none hover:bg-accent focus-visible:bg-accent aria-pressed:bg-accent/60 pointer-coarse:py-2.5"
                    onClick={() => onToggle(session.id)}
                  >
                    <Mark session={session} unread={unread(session, false)} />
                    <span className="min-w-0 flex-1 truncate">{session.title ?? t('side.session.new')}</span>
                    {held.has(session.id) && <Icon name="check" className="text-[1.125rem]! text-primary" />}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </Window>
  )
}
