import { useEffect, useState } from 'react'
import { lasted } from '@/lib/time'

/** The time from `since` to `until`, in seconds since 1970: counted to the second until it ends. */
export function Elapsed({ since, until }: { since: number; until?: number }) {
  const [now, setNow] = useState(() => Date.now() / 1000)
  useEffect(() => {
    if (until !== undefined) return
    const ticking = setInterval(() => setNow(Date.now() / 1000), 1000)
    return () => clearInterval(ticking)
  }, [until])
  return <time className="tabular-nums">{lasted((until ?? now) - since)}</time>
}
