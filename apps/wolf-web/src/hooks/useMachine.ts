import { useEffect, useState } from 'react'
import type { MachineReading } from '@/contracts.gen'
import { api } from '@/lib/api'
import { type Measures, measured } from '@/lib/health/measures'

const RETRY_MS = 2000
/** How far back, in seconds, the lines of the readings go. */
export const WINDOW = 60

export interface Watched {
  reading?: MachineReading
  /** What each reading of the last `WINDOW` seconds measured, the newest last. */
  history: Measures[]
  connected: boolean
}

/**
 * The machine while it is looked at: the stream is open only while the page is shown, since
 * every second it is open the server reads the whole machine for it.
 */
export function useMachine(): Watched {
  const [watched, setWatched] = useState<Watched>({ history: [], connected: false })
  useEffect(() => {
    let socket: WebSocket | undefined
    let retry: ReturnType<typeof setTimeout> | undefined
    const open = () => {
      clearTimeout(retry)
      if (socket || document.hidden) return
      const opened = (socket = api.machine())
      opened.onopen = () => setWatched((was) => ({ ...was, connected: true }))
      opened.onmessage = (message) => {
        const reading = JSON.parse(message.data as string) as MachineReading
        setWatched(({ history }) => ({
          reading,
          history: [...history.filter(({ at }) => at > reading.at - WINDOW && at < reading.at), measured(reading)],
          connected: true,
        }))
      }
      opened.onclose = () => {
        if (socket !== opened) return
        socket = undefined
        setWatched((was) => ({ ...was, connected: false }))
        retry = setTimeout(open, RETRY_MS)
      }
    }
    const shut = () => {
      clearTimeout(retry)
      const closing = socket
      socket = undefined
      closing?.close()
    }
    const toggle = () => (document.hidden ? shut() : open())
    open()
    document.addEventListener('visibilitychange', toggle)
    return () => {
      document.removeEventListener('visibilitychange', toggle)
      shut()
    }
  }, [])
  return watched
}
