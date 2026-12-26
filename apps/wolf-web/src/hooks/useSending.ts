import { useState } from 'react'

/** Something a person sends and waits for: whether it is on its way, and what kept it from being done. */
export function useSending() {
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<Error>()
  const send = async <T,>(work: Promise<T>, onDone: (answer: T) => void) => {
    setSending(true)
    setError(undefined)
    try {
      onDone(await work)
    } catch (thrown) {
      setError(thrown as Error)
    } finally {
      setSending(false)
    }
  }
  return { sending, error, send }
}
