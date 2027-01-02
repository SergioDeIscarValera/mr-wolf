import { useEffect, useState } from 'react'
import type { LastSaid } from '@/contracts.gen'
import { api } from '@/lib/api'
import { whileShown } from '@/lib/whileShown'

/** The last thing said in each session, by its id, while it is looked at. It marks none of them as read. */
export function useSaid(): ReadonlyMap<string, LastSaid> {
  const [said, setSaid] = useState<ReadonlyMap<string, LastSaid>>(new Map())
  useEffect(
    () =>
      whileShown({
        connect: api.said,
        onMessage: (data) => {
          const lines = JSON.parse(data) as LastSaid[]
          setSaid((held) => new Map([...held, ...lines.map((line) => [line.session, line] as const)]))
        },
      }),
    [],
  )
  return said
}
