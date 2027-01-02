import { useEffect, useState } from 'react'
import type { MachineReading } from '@/contracts.gen'
import { api } from '@/lib/api'
import { type Measures, measured } from '@/lib/health/measures'
import { whileShown } from '@/lib/whileShown'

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
 * every `every` seconds it is open the server reads the whole machine for it.
 */
export function useMachine(every = 1): Watched {
  const [watched, setWatched] = useState<Watched>({ history: [], connected: false })
  useEffect(() => {
    const hear = (data: string) => {
      const reading = JSON.parse(data) as MachineReading
      setWatched(({ history }) => ({
        reading,
        history: [...history.filter(({ at }) => at > reading.at - WINDOW && at < reading.at), measured(reading)],
        connected: true,
      }))
    }
    return whileShown({
      connect: () => {
        // It reads every second: too much for who asked for less.
        if (every > 1) return api.machine(every)
        const reached = ahead
        ahead = undefined
        if (reached?.heard) hear(reached.heard.data as string)
        return reached?.socket ?? api.machine()
      },
      onMessage: hear,
      onConnected: (connected) => setWatched((was) => ({ ...was, connected })),
    })
  }, [every])
  return watched
}
