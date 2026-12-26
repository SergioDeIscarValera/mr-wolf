import { useEffect, useState } from 'react'
import type { Analytics } from '@/contracts.gen'
import { api } from '@/lib/api'

// The tables move with every turn, but nobody reads a chart to the second.
const REFRESH_MS = 60_000

interface Read {
  analytics: Analytics
  readAt: number
}

// The last reading outlives the view, which opens on it at once while it is read again.
let last: Read | undefined
let coming: Promise<Read> | undefined

export function forgetAnalytics() {
  last = undefined
}

/** What a reading holds besides the moment it was taken: the same tables read twice say the same. */
const content = (analytics: Analytics) => JSON.stringify({ ...analytics, generated_at: 0 })

/**
 * The analytics, asked for once however many wait for them. A reading that changed nothing keeps
 * the tables as they were, so no chart is drawn again.
 */
export function readAnalytics(): Promise<Read> {
  coming ??= api
    .analytics()
    .then((read) => {
      const same = last && content(last.analytics) === content(read)
      return (last = { analytics: same && last ? last.analytics : read, readAt: read.generated_at })
    })
    .finally(() => (coming = undefined))
  return coming
}

/** The analytics, read while they are looked at. What was read stays shown while it is read again. */
export function useAnalytics() {
  const [read, setRead] = useState(last)
  const [reading, setReading] = useState(true)
  const [error, setError] = useState<string>()
  useEffect(() => {
    let left = false
    const refresh = () => {
      setReading(true)
      readAnalytics()
        .then(
          (read) => {
            if (left) return
            setRead(read)
            setError(undefined)
          },
          (thrown: Error) => !left && setError(thrown.message),
        )
        .finally(() => !left && setReading(false))
    }
    refresh()
    const timer = setInterval(refresh, REFRESH_MS)
    return () => {
      left = true
      clearInterval(timer)
    }
  }, [])
  return { ...read, reading, error }
}
