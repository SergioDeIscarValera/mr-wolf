import { type RefObject, useCallback, useEffect, useRef, useState } from 'react'
import type { BrowserClipboard, BrowserCursor, BrowserInput, BrowserList, BrowserState } from '@/contracts.gen'
import { api } from '@/lib/api'
import { copy } from '@/lib/clipboard'

const RETRY_MS = 1000
// A divider being dragged passes through many sizes: only the one it is left at is asked for.
const RESTS_MS = 120
// Why the server closed the view, by the code it gave. Only a server with no browser is final.
export const NO_BROWSER = 'no_browser'
type Said = (BrowserState & { type: 'state' }) | (BrowserClipboard & { type: 'clipboard' }) | (BrowserList & { type: 'list' }) | (BrowserCursor & { type: 'cursor' })

/**
 * The browser of the server at the other end of a socket: what it says of itself, its picture
 * drawn on `board`, and `send` for what the person does. It is told how much `room` there is
 * for the picture, so none comes bigger than it is seen, and whether to `fit` the page to it.
 * While nobody looks at this page nothing is sent to it.
 */
export function useRemote(board: RefObject<HTMLCanvasElement | null>, room: RefObject<HTMLElement | null>, fit: boolean) {
  const [state, setState] = useState<BrowserState>()
  // How wide the picture is for its height: the shape the board keeps in the room it gets.
  const [shape, setShape] = useState<number>()
  // The list of the page that was pressed, until it is picked from or left.
  const [list, setList] = useState<BrowserList>()
  // The shape the page gives the pointer that is over it.
  const [cursor, setCursor] = useState<string>()
  // What the server said when it would not show the browser.
  const [failed, setFailed] = useState<string>()
  // Asking again is a new connection.
  const [attempt, setAttempt] = useState(0)
  const socket = useRef<WebSocket>(undefined)
  const fits = useRef(fit)

  const send = useCallback((input: BrowserInput) => {
    if (socket.current?.readyState === WebSocket.OPEN) socket.current.send(JSON.stringify(input))
  }, [])
  const measure = useCallback(() => {
    const { clientWidth: width = 0, clientHeight: height = 0 } = room.current ?? {}
    // Hidden, it has no size to say: it says it when it is shown.
    if (width > 0 && height > 0) send({ type: 'room', width, height, density: Math.min(4, Math.max(0.5, devicePixelRatio)), fit: fits.current })
  }, [room, send])

  useEffect(() => {
    let retry: ReturnType<typeof setTimeout>
    let left = false
    let lost = false
    let pen: CanvasRenderingContext2D | null | undefined
    const draw = async (sent: Blob) => {
      const picture = await createImageBitmap(sent)
      const on = board.current
      if (on && !left) {
        if (on.width !== picture.width || on.height !== picture.height) {
          on.width = picture.width
          on.height = picture.height
          setShape(picture.width / picture.height)
        }
        pen ??= on.getContext('2d', { alpha: false })
        pen?.drawImage(picture, 0, 0)
      }
      picture.close()
    }
    const connect = () => {
      clearTimeout(retry)
      lost = false
      const opened = api.browser()
      socket.current = opened
      // A new connection knows nothing of this viewer.
      opened.onopen = () => {
        measure()
        if (document.hidden) send({ type: 'look', on: false })
      }
      opened.onmessage = (message) => {
        if (typeof message.data === 'string') {
          const said = JSON.parse(message.data) as Said
          if (said.type === 'clipboard') void copy(said.text)
          else if (said.type === 'list') setList(said)
          else if (said.type === 'cursor') setCursor(said.shape)
          else setState(said)
          return
        }
        // Drawn, or not a picture at all: either way the next one may come. One at a time,
        // so a slow link shows the page as it is and not a queue of how it was.
        const seen = () => opened.readyState === WebSocket.OPEN && opened.send(JSON.stringify({ type: 'seen' }))
        void draw(message.data as Blob).then(seen, seen)
      }
      opened.onclose = (event) => {
        if (left) return
        // 4404: this deployment opens no browser, or it would not start: not asked again by itself.
        if (event.code === 4404) return setFailed(event.reason || NO_BROWSER)
        lost = true
        // With nobody looking it is not asked for: that would keep the browser open for nobody.
        if (!document.hidden) retry = setTimeout(connect, RETRY_MS)
      }
    }
    const looked = () => {
      if (lost && !document.hidden) connect()
      else send({ type: 'look', on: !document.hidden })
    }
    connect()
    document.addEventListener('visibilitychange', looked)
    return () => {
      left = true
      clearTimeout(retry)
      document.removeEventListener('visibilitychange', looked)
      socket.current?.close()
    }
  }, [attempt, board, measure, send])

  useEffect(() => {
    fits.current = fit
    measure()
  }, [fit, measure])
  useEffect(() => {
    if (!room.current || typeof ResizeObserver === 'undefined') return
    let rest: ReturnType<typeof setTimeout>
    const resized = new ResizeObserver(() => {
      clearTimeout(rest)
      rest = setTimeout(measure, RESTS_MS)
    })
    resized.observe(room.current)
    return () => {
      clearTimeout(rest)
      resized.disconnect()
    }
  }, [room, measure])

  const again = () => {
    setFailed(undefined)
    setAttempt((count) => count + 1)
  }
  return { state, shape, list, close: () => setList(undefined), cursor, failed, again, send }
}
