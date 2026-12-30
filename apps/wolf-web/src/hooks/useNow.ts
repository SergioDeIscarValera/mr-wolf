import { useEffect, useState } from 'react'

/** The time, in seconds since 1970, drawn again every `every` milliseconds. */
export function useNow(every: number) {
  const [now, setNow] = useState(() => Date.now() / 1000)
  useEffect(() => {
    const ticking = setInterval(() => setNow(Date.now() / 1000), every)
    return () => clearInterval(ticking)
  }, [every])
  return now
}
