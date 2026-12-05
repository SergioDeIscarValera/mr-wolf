import { useEffect, useState } from 'react'
import { lasted } from '@/lib/time'

/** The time gone since `since`, in seconds since 1970, counted to the second. */
export function Elapsed({ since }: { since: number }) {
  const [now, setNow] = useState(() => Date.now() / 1000)
  useEffect(() => {
    const ticking = setInterval(() => setNow(Date.now() / 1000), 1000)
    return () => clearInterval(ticking)
  }, [])
  return <time className="tabular-nums">{lasted(now - since)}</time>
}
