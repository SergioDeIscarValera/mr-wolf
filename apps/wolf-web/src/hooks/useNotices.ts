import { useCallback, useEffect, useMemo, useState } from 'react'
import type { Topic } from '@/contracts.gen'
import { useKept } from '@/hooks/useKept'
import { useStored } from '@/hooks/useStored'
import { DEVICE } from '@/lib/api'
import { type Reach, reach, subscribe, unsubscribe, type Wanted } from '@/lib/notices/push'

export const TOPICS: Topic[] = ['waiting', 'finished', 'jobs', 'machine']
const NOTHING: Wanted = { id: '', topics: TOPICS, mine: false }

/** What keeps the notices from this device: its browser, or the person, who told it no. */
export type Refusal = Exclude<Reach, 'able'> | 'denied' | 'failed'

const allowed = () => 'Notification' in window && Notification.permission === 'granted'

/** The notices of this device: whether it gets them, of what, and what keeps it from them. */
export function useNotices() {
  const [wanted, want] = useStored(DEVICE, NOTHING)
  const [refused, setRefused] = useState<Refusal>()
  const [turning, setTurning] = useState(false)
  const [offered, setOffered] = useKept('wolf.notices.offered')
  const on = wanted.id !== '' && allowed()

  /** Has the browser and the server do as `next` says, and says what kept them from it. */
  const settle = useCallback(
    async (next: Wanted): Promise<Refusal | undefined> => {
      const able = reach()
      if (able !== 'able') return able
      try {
        // Asked before anything is waited for: an iPhone lets it be asked only under a tap.
        if ((await Notification.requestPermission()) !== 'granted') return 'denied'
        await subscribe(next)
        want(() => next)
      } catch {
        return 'failed'
      }
    },
    [want],
  )
  /** Says whether it was done. */
  const change = useCallback(
    async (part: Partial<Wanted>) => {
      setTurning(true)
      const refusal = await settle({ ...wanted, ...part })
      setRefused(refusal)
      setTurning(false)
      return !refusal
    },
    [settle, wanted],
  )
  const start = useCallback(() => {
    setOffered(true)
    return change({ id: wanted.id || crypto.randomUUID() })
  }, [change, setOffered, wanted.id])
  const stop = useCallback(async () => {
    if (!wanted.id) return
    want((held) => ({ ...held, id: '' }))
    await unsubscribe(wanted.id).catch(() => {})
  }, [want, wanted.id])

  // Since the last time the browser may be reached elsewhere, or the server have lost it.
  const [known] = useState(wanted)
  useEffect(() => {
    if (known.id && allowed()) subscribe(known).catch(() => {})
  }, [known])

  const offerable = !on && !offered && reach() !== 'unable'
  const leave = useCallback(() => setOffered(true), [setOffered])
  return useMemo(
    () => ({ on, wanted, refused, turning, offerable, leave, start, stop, change }),
    [on, wanted, refused, turning, offerable, leave, start, stop, change],
  )
}

export type Notices = ReturnType<typeof useNotices>
