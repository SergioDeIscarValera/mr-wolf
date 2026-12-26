import type { ReactNode } from 'react'
import { Initials } from '@/components/people/Initials'
import type { Person } from '@/contracts.gen'
import { nameOf } from '@/hooks/usePeople'
import { t } from '@/lib/i18n'

/** A person in a list, with what can be done about them at the end. */
export function PersonLine({ person, note, children }: { person: Person; note?: string; children?: ReactNode }) {
  const name = nameOf(person)
  const detail = [note, person.invited && t('people.invited'), person.email !== name && person.email].filter(Boolean)
  return (
    <li className="flex min-h-11 items-center gap-2.5 py-1">
      <Initials person={person} className="size-7 text-[0.6875rem]" />
      <span className="min-w-0 flex-1">
        <span className="block truncate">{name}</span>
        {detail.length > 0 && <span className="block truncate text-xs text-muted-foreground">{detail.join(' · ')}</span>}
      </span>
      {children}
    </li>
  )
}
