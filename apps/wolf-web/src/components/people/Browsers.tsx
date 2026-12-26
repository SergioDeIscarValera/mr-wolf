import { useCallback, useEffect, useState } from 'react'
import { Failure } from '@/components/Failure'
import { Icon } from '@/components/Icon'
import { RowButton } from '@/components/RowButton'
import type { Entry } from '@/contracts.gen'
import { useSending } from '@/hooks/useSending'
import { readAgent } from '@/lib/agent'
import { api } from '@/lib/api'
import { t } from '@/lib/i18n'
import { ago } from '@/lib/time'

const browserOf = ({ agent }: Entry) => {
  const known = readAgent(agent)
  return known ? t('people.browser', known) : t('people.browser.unknown')
}

/** The browsers a person is logged in on, each to be turned away from here. */
export function Browsers() {
  const [entries, setEntries] = useState<Entry[]>([])
  const [now] = useState(() => Date.now() / 1000)
  const { error, send } = useSending()
  const read = useCallback(() => api.logins().then(setEntries), [])
  useEffect(() => {
    // What it cannot read now it reads the next time the window opens.
    read().catch(() => {})
  }, [read])
  return (
    <section className="border-t pt-3">
      <h3 className="mb-1 font-medium">{t('people.logins')}</h3>
      <ul className="divide-y">
        {entries.map((entry) => (
          <li key={entry.id} className="flex min-h-11 items-center gap-2.5 py-1">
            <Icon name="devices" className="text-[1.125rem]! text-muted-foreground" />
            <span className="min-w-0 flex-1">
              <span className="block truncate">{browserOf(entry)}</span>
              <span className="block text-xs text-muted-foreground">
                {entry.current ? t('people.logins.current') : t('people.logins.seen', { when: ago(entry.seen_at, now) })}
              </span>
            </span>
            {!entry.current && (
              <RowButton
                label={t('people.logins.close', { browser: browserOf(entry) })}
                hint={t('app.logout')}
                icon="logout"
                onClick={() => void send(api.closeLogin(entry.id).finally(read), () => {})}
              />
            )}
          </li>
        ))}
      </ul>
      <Failure>{error?.message}</Failure>
    </section>
  )
}
