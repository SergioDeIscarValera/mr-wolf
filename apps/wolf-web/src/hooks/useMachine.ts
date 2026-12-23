import { useEffect, useState } from 'react'
import type { MachineReading } from '@/contracts.gen'
import { api } from '@/lib/api'
import { type Measures, measured } from '@/lib/health/measures'

const RETRY_MS = 2000
// How long a stream opened ahead waits for the view it was opened for.
const AHEAD_MS = 3000
/** How far back, in seconds, the lines of the readings go. */
export const WINDOW = 60

export interface Watched {
  reading?: MachineReading
  /** What each reading of the last `WINDOW` seconds measured, the newest last. */
  history: Measures[]
  connected: boolean
}

interface Ahead {
  socket: WebSocket
  /** The last reading it gave while nobody took it. */
  heard?: MessageEvent
}

let ahead: Ahead | undefined

/**
 * Opens the stream for a view about to be shown. The first reading takes the server a quarter of
 * a second, since what the machine does is the difference of two: by the click it is on its way.
 */
export function reachMachine() {
  if (ahead) return
  const opened: Ahead = (ahead = { socket: api.machine() })
  opened.socket.onmessage = (message) => {
    opened.heard = message
  }
  opened.socket.onclose = () => {
    if (ahead === opened) ahead = undefined
  }
  setTimeout(() => {
    if (ahead !== opened) return
    ahead = undefined
    opened.socket.close()
  }, AHEAD_MS)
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
      const reached = ahead
      ahead = undefined
      const opened = (socket = reached?.socket ?? api.machine())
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
      if (reached?.heard) opened.onmessage(reached.heard)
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
