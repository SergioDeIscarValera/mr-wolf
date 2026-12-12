import { useEffect, useState } from 'react'
import type { Frame } from '@/contracts.gen'
import { api } from '@/lib/api'
import type { Conversations } from '@/lib/conversations'
import { EMPTY, add } from '@/lib/transcript'

const RETRY_MS = 1000
const FINAL = [1000, 4404]

/**
 * The transcript of one session, kept through dropped connections, and whether it holds all
 * there was once opened. Key the caller by `id`.
 */
export function useSession(id: string, conversations?: Conversations) {
  const [transcript, setTranscript] = useState(() => conversations?.get(id) ?? EMPTY)
  const [dropped, setDropped] = useState(false)
  const [loaded, setLoaded] = useState(() => conversations?.get(id) !== undefined)

  useEffect(() => {
    if (loaded) conversations?.keep(id, transcript)
  }, [conversations, id, loaded, transcript])

  useEffect(() => {
    let last = conversations?.get(id)?.last ?? 0
    let socket: WebSocket
    let retry: ReturnType<typeof setTimeout>
    let left = false
    // The frames ready together come in one message, a whole transcript on opening: drawn at
    // once, the chat shows only its end, never each page of it on the way there.
    let waiting: Frame[] = []
    let drawing = 0
    const draw = () => {
      drawing = 0
      const frames = waiting
      waiting = []
      setTranscript((seen) => add(seen, frames))
      setLoaded(true)
    }

    const connect = () => {
      socket = api.stream(id, last)
      socket.onopen = () => setDropped(false)
      socket.onmessage = (message) => {
        const frames = JSON.parse(message.data) as Frame[]
        if (frames.length === 0) return setLoaded(true)
        last = frames[frames.length - 1].seq
        waiting = waiting.concat(frames)
        drawing ||= requestAnimationFrame(draw)
      }
      socket.onclose = (event) => {
        setDropped(true)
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
  }, [conversations, id])

  return { transcript, dropped, loaded }
}
