import { useMemo } from 'react'
import type { SessionInfo } from '@/contracts.gen'
import { useStored } from '@/hooks/useStored'

/**
 * The sessions this browser keeps on the control page, in the order they were added, and the one
 * whose chat is shown. One archived is back in its place once it is at work again.
 */
export function useControlled(sessions: SessionInfo[]) {
  const [ids, store] = useStored<string[]>('wolf.control', [])
  const [asked, ask] = useStored<string | null>('wolf.control.shown', null)
  const controlled = useMemo(() => {
    const known = new Map(sessions.map((session) => [session.id, session]))
    return ids.flatMap((id) => known.get(id) ?? [])
  }, [ids, sessions])
  return {
    controlled,
    shown: controlled.find(({ id }) => id === asked) ?? controlled.at(0),
    show: (id: string) => ask(() => id),
    toggle: (id: string) => store((held) => (held.includes(id) ? held.filter((one) => one !== id) : [...held, id])),
  }
}
