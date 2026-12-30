import { createContext, useContext } from 'react'
import type { Person } from '@/contracts.gen'
import { t } from '@/lib/i18n'

/** Whoever is logged in, where the deployment has a login, and everybody known to it, who left too. */
export const Crew = createContext<{ me?: Person; people: Person[] }>({ people: [] })

// The person every deployment has.
const ADMIN = 'admin'

export const nameOf = ({ id, name, email }: Person) => name || email || t(id === ADMIN ? 'people.admin' : 'people.unknown')

export function usePeople() {
  const { me, people } = useContext(Crew)
  const known = new Map(people.map((person) => [person.id, person]))
  return {
    me,
    people,
    /** Where there is no login, whoever is there is the administrator. */
    admin: !me || me.id === ADMIN,
    /** Whether whose a thing is has to be said at all. */
    several: Boolean(me) && people.length > 1,
    person: (id: string): Person => known.get(id) ?? { id },
  }
}
