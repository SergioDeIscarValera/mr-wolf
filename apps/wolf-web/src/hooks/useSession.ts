import { useEffect, useState } from 'react'
import type { Frame } from '@/contracts.gen'
import { api } from '@/lib/api'
import { EMPTY, add } from '@/lib/transcript'

const RETRY_MS = 1000
const FINAL = [1000, 4404]

/** The transcript of one session, kept through dropped connections. Key the caller by `id`. */
export function useSession(id: string) {
  const [transcript, setTranscript] = useState(EMPTY)
  const [connected, setConnected] = useState(false)

  useEffect(() => {
    let last = 0
    let socket: WebSocket
    let retry: ReturnType<typeof setTimeout>
    let left = false
    // Frames arrive in bursts, a whole transcript at once on a reload: draw once a frame.
    let waiting: Frame[] = []
    let drawing = 0
    const draw = () => {
      drawing = 0
      const frames = waiting
      waiting = []
      setTranscript((seen) => add(seen, frames))
    }

    const connect = () => {
      socket = api.stream(id, last)
      socket.onopen = () => setConnected(true)
      socket.onmessage = (message) => {
        const frame = JSON.parse(message.data) as Frame
        last = frame.seq
        waiting.push(frame)
        drawing ||= requestAnimationFrame(draw)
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
      cancelAnimationFrame(drawing)
      socket.close()
    }
  }, [id])

  return { transcript, connected }
}
