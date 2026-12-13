import { useEffect, useState } from 'react'
import type { Analytics } from '@/contracts.gen'
import { api } from '@/lib/api'

// The tables move with every turn, but nobody reads a chart to the second.
const REFRESH_MS = 60_000

/** What a reading holds besides the moment it was taken: the same tables read twice say the same. */
const content = (analytics: Analytics) => JSON.stringify({ ...analytics, generated_at: 0 })

/**
 * The analytics, read while they are looked at. What was read stays shown while it is read again,
 * and a reading that changed nothing keeps the tables as they were, so no chart is drawn again.
 */
export function useAnalytics() {
  const [analytics, setAnalytics] = useState<Analytics>()
  const [readAt, setReadAt] = useState<number>()
  const [reading, setReading] = useState(true)
  const [error, setError] = useState<string>()
  useEffect(() => {
    let left = false
    let last = ''
    const read = () => {
      setReading(true)
      api.analytics().then(
        (read) => {
          if (left) return
          const now = content(read)
          if (now !== last) setAnalytics(read)
          last = now
          setReadAt(read.generated_at)
          setError(undefined)
          setReading(false)
        },
        (thrown: Error) => {
          if (left) return
          setError(thrown.message)
          setReading(false)
        },
      )
    }
    read()
    const timer = setInterval(read, REFRESH_MS)
    return () => {
      left = true
      clearInterval(timer)
    }
  }, [])
  return { analytics, readAt, reading, error }
}
