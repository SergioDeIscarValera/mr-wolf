import '@xterm/xterm/css/xterm.css'
import { FitAddon } from '@xterm/addon-fit'
import { Terminal } from '@xterm/xterm'
import { useEffect, useRef, useState } from 'react'
import { Icon } from '@/components/Icon'
import { Spinner } from '@/components/Spinner'
import { Button } from '@/components/ui/button'
import type { TerminalInput, TerminalWritten } from '@/contracts.gen'
import { api } from '@/lib/api'
import { copy } from '@/lib/clipboard'
import { t } from '@/lib/i18n'

const RETRY_MS = 1000
const encoder = new TextEncoder()
const NONE = 4404
const ENDED = 4410
// The poster again, in the colours a terminal takes.
const THEME = {
  background: '#0c0b09',
  foreground: '#efe7d6',
  cursor: '#f1c32d',
  cursorAccent: '#0c0b09',
  selectionBackground: '#f1c32d55',
  black: '#211f1c',
  brightBlack: '#a49e91',
  red: '#f84a54',
  yellow: '#f1c32d',
  white: '#efe7d6',
}
// What a phone's keyboard lacks, as the bytes a terminal sends for each.
const KEYS = [
  { label: 'Esc', data: '\x1b' },
  { label: 'Tab', data: '\t', icon: 'keyboard_tab' },
  { label: 'Ctrl C', data: '\x03' },
  { label: '↑', data: '\x1b[A', icon: 'arrow_upward' },
  { label: '↓', data: '\x1b[B', icon: 'arrow_downward' },
] as const

type Link = 'opening' | 'open' | 'ended' | 'none'

interface Props {
  session: string
  /** A command to leave at the prompt; `n` changes each time it is asked for, the same or not. */
  command?: { text: string; n: number }
  /** Hands text to the box where the person writes to the session. */
  onSend: (text: string) => void
}

/** What the person picked out of the terminal, or else all it shows, without the empty end. */
function shown(terminal: Terminal) {
  const picked = terminal.getSelection()
  if (picked.trim()) return picked.trimEnd()
  const { active } = terminal.buffer
  const lines: string[] = []
  for (let row = active.viewportY; row < active.viewportY + terminal.rows; row++) {
    const line = active.getLine(row)
    if (!line) continue
    // A line too long for the width goes on in the next row: it is one line, as it was printed.
    const goesOn = active.getLine(row + 1)?.isWrapped ?? false
    const text = line.translateToString(!goesOn)
    if (line.isWrapped && lines.length > 0) lines[lines.length - 1] += text
    else lines.push(text)
  }
  return lines.join('\n').trimEnd()
}

/**
 * The terminal of a session: the shell of the server, in its project, for what only the
 * person can type. It lives on the server: closing this view leaves it as it is.
 */
export default function TerminalView({ session, command, onSend }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const terminal = useRef<Terminal>(undefined)
  const socket = useRef<WebSocket>(undefined)
  // The command asked for while there was no connection to write it on.
  const waiting = useRef<string>(undefined)
  const [link, setLink] = useState<Link>('opening')
  const [busy, setBusy] = useState(false)
  const [attempt, setAttempt] = useState(0)

  const control = (input: TerminalInput) => {
    if (socket.current?.readyState !== WebSocket.OPEN) return false
    socket.current.send(JSON.stringify(input))
    return true
  }
  const type = (data: string) => {
    if (socket.current?.readyState === WebSocket.OPEN) socket.current.send(encoder.encode(data))
  }

  useEffect(() => {
    const on = box.current
    if (!on) return
    const screen = new Terminal({
      cursorBlink: true,
      fontFamily: "'JetBrains Mono Variable', ui-monospace, monospace",
      fontSize: 13,
      scrollback: 5000,
      theme: THEME,
    })
    const fit = new FitAddon()
    screen.loadAddon(fit)
    screen.open(on)
    terminal.current = screen
    // Copy and paste as a terminal on a desk does them: Control C stays the interrupt.
    screen.attachCustomKeyEventHandler((event) => {
      if (event.type !== 'keydown' || !event.ctrlKey || !event.shiftKey) return true
      if (event.code === 'KeyC') {
        void copy(screen.getSelection())
        return false
      }
      return event.code !== 'KeyV'
    })
    const typed = screen.onData(type)
    // Some keys a program asks for, such as a press of the mouse, come as raw bytes.
    const raw = screen.onBinary((data) => {
      if (socket.current?.readyState === WebSocket.OPEN)
        socket.current.send(Uint8Array.from(data, (character) => character.charCodeAt(0)))
    })
    const sized = screen.onResize(({ cols, rows }) => control({ type: 'resize', cols, rows }))
    const resized = new ResizeObserver(() => {
      // Hidden, it has no size to take: it takes it again when it is shown.
      if (on.clientWidth > 0 && on.clientHeight > 0) fit.fit()
    })
    resized.observe(on)

    let left = false
    let retry: ReturnType<typeof setTimeout>
    const connect = () => {
      const opened = api.terminal(session)
      socket.current = opened
      opened.onopen = () => {
        // What the shell said comes again whole: the screen starts clean to take it.
        screen.reset()
        setLink('open')
        control({ type: 'resize', cols: screen.cols, rows: screen.rows })
        if (waiting.current) control({ type: 'command', command: waiting.current })
        waiting.current = undefined
      }
      opened.onmessage = ({ data }) => {
        if (typeof data !== 'string') {
          screen.write(new Uint8Array(data as ArrayBuffer))
          return
        }
        const { written } = JSON.parse(data) as TerminalWritten
        setBusy(!written)
        // Written: the key that runs it is the person's, and the terminal is where they press it.
        if (written) screen.focus()
      }
      opened.onclose = ({ code }) => {
        if (left) return
        if (code === ENDED) setLink('ended')
        else if (code === NONE) setLink('none')
        else {
          setLink('opening')
          retry = setTimeout(connect, RETRY_MS)
        }
      }
    }
    connect()
    return () => {
      left = true
      clearTimeout(retry)
      socket.current?.close()
      resized.disconnect()
      typed.dispose()
      raw.dispose()
      sized.dispose()
      screen.dispose()
    }
    // A new connection when the shell ended and another is asked for: `attempt`.
  }, [session, attempt])

  // Each time it is asked for, even when it is the same command: it comes as a new object.
  useEffect(() => {
    if (command && !control({ type: 'command', command: command.text })) waiting.current = command.text
  }, [command])

  return (
    <section aria-label={t('terminal.label')} className="flex min-h-0 min-w-0 flex-1 flex-col bg-background">
      <header className="flex shrink-0 items-center gap-1 border-b px-2 py-1.5">
        <p className="flex min-w-0 flex-1 items-center gap-2 px-1 text-xs text-muted-foreground" role="status">
          {link === 'opening' && <Spinner className="size-3" />}
          <span className="truncate">{t(`terminal.${link}`)}</span>
        </p>
        <Button
          size="sm"
          variant="outline"
          title={t('terminal.send.hint')}
          disabled={link !== 'open' && link !== 'ended'}
          onClick={() => terminal.current && onSend(shown(terminal.current))}
        >
          <Icon name="forward_to_inbox" className="text-[1rem]!" />
          {t('terminal.send')}
        </Button>
      </header>
      {busy && (
        <p role="alert" className="flex shrink-0 items-center gap-2 border-b bg-warning/10 px-3 py-1.5 text-xs text-warning">
          <Icon name="error" className="text-[1rem]!" />
          {t('terminal.busy')}
        </p>
      )}
      <div className="relative min-h-0 flex-1 bg-[#0c0b09] py-1 pl-2">
        <div ref={box} className="size-full" />
        {(link === 'ended' || link === 'none') && (
          <div className="absolute inset-0 grid place-items-center bg-background/80">
            <div className="flex flex-col items-center gap-3 text-center">
              <p className="text-sm text-muted-foreground">{t(link === 'ended' ? 'terminal.gone' : 'terminal.off')}</p>
              {link === 'ended' && (
                <Button size="sm" onClick={() => setAttempt((count) => count + 1)}>
                  <Icon name="restart_alt" className="text-[1rem]!" />
                  {t('terminal.again')}
                </Button>
              )}
            </div>
          </div>
        )}
      </div>
      {/* A phone has none of these keys: here they are, for the shell. */}
      <div className="hidden shrink-0 gap-1 border-t p-1.5 pointer-coarse:flex">
        {KEYS.map((key) => (
          <button
            key={key.label}
            aria-label={key.label}
            className="flex h-9 min-w-11 flex-1 items-center justify-center rounded-md border font-mono text-xs outline-none active:bg-accent"
            // Keeps the keyboard of the phone where it is: the field of the terminal keeps the focus.
            onPointerDown={(event) => event.preventDefault()}
            onClick={() => type(key.data)}
          >
            {'icon' in key ? <Icon name={key.icon} className="text-[1.125rem]!" /> : key.label}
          </button>
        ))}
      </div>
    </section>
  )
}
