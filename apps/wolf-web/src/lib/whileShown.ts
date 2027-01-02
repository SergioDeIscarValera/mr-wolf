const RETRY_MS = 2000

interface Stream {
  connect: () => WebSocket
  onMessage: (data: string) => void
  onConnected?: (connected: boolean) => void
}

/** Holds a stream open only while the page is looked at, and opens one that drops again. Returns what to call to stop. */
export function whileShown({ connect, onMessage, onConnected }: Stream) {
  let socket: WebSocket | undefined
  let retry: ReturnType<typeof setTimeout> | undefined
  const open = () => {
    clearTimeout(retry)
    if (socket || document.hidden) return
    const opened = (socket = connect())
    opened.onopen = () => onConnected?.(true)
    opened.onmessage = ({ data }) => onMessage(data as string)
    opened.onclose = () => {
      if (socket !== opened) return
      socket = undefined
      onConnected?.(false)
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
}
