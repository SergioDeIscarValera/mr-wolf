import { useEffect, useState } from 'react'
import type { Frame } from '@/contracts.gen'
import { api } from '@/lib/api'

const RETRY_MS = 1000
const FINAL = [1000, 4404]

/** The events of one session, kept through dropped connections. Key the caller by `id`. */
export function useSession(id: string) {
  const [frames, setFrames] = useState<Frame[]>([])
  const [connected, setConnected] = useState(false)

  useEffect(() => {
    let last = 0
    let socket: WebSocket
    let retry: ReturnType<typeof setTimeout>
    let left = false

    const connect = () => {
      socket = api.stream(id, last)
      socket.onopen = () => setConnected(true)
      socket.onmessage = (message) => {
        const frame = JSON.parse(message.data) as Frame
        last = frame.seq
        setFrames((seen) => [...seen, frame])
      }
      socket.onclose = (event) => {
        setConnected(false)
        if (!left && !FINAL.includes(event.code)) retry = setTimeout(connect, RETRY_MS)
      }
    }
    connect()

    return () => {
      left = true
      clearTimeout(retry)
      socket.close()
    }
  }, [id])

  return { frames, connected }
}
