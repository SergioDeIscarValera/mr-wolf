import { type KeyboardEvent, type PointerEvent, useCallback, useEffect, useRef, useState } from 'react'
import { Icon } from '@/components/Icon'
import { Spinner } from '@/components/Spinner'
import { Button } from '@/components/ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import type { BrowserClipboard, BrowserInput, BrowserState, Key as KeyInput } from '@/contracts.gen'
import { api } from '@/lib/api'
import { copy } from '@/lib/clipboard'
import { cn } from '@/lib/utils'
import { type Key, t } from '@/lib/i18n'

const RETRY_MS = 1000
// Why the server closed the view, by the code it gave. Only a server with no browser is final.
const NO_BROWSER = 'no_browser'
const FAILURES: Record<string, Key> = { [NO_BROWSER]: 'view.none', browser_busy: 'view.held' }
// How big the picture comes, against the page: smaller arrives sooner.
const SCALES = [1, 0.75, 0.5]
const SCALE = 'wolf.view.scale'

function kept(): number {
  try {
    const scale = Number(localStorage.getItem(SCALE))
    return SCALES.includes(scale) ? scale : 1
  } catch {
    return 1
  }
}
const BUTTONS = ['left', 'middle', 'right'] as const
const small =
  'grid size-7 shrink-0 place-items-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-40 pointer-coarse:size-9'

/** Alt 1, Control 2, Meta 4, Shift 8, added up, as the browser on the other side counts them. */
const modifiers = (event: { altKey: boolean; ctrlKey: boolean; metaKey: boolean; shiftKey: boolean }) =>
  (event.altKey ? 1 : 0) + (event.ctrlKey ? 2 : 0) + (event.metaKey ? 4 : 0) + (event.shiftKey ? 8 : 0)

const copied = (said: BrowserState | BrowserClipboard): said is BrowserClipboard => said.type === 'clipboard'

type Edit = NonNullable<KeyInput['commands']>[number]
const EDITS: Record<string, Edit> = { a: 'selectAll', c: 'copy', x: 'cut', y: 'redo' }

/** What a shortcut edits on the page, with Command on a Mac as with Control elsewhere. */
function edits(event: KeyboardEvent): Edit[] {
  if (!(event.ctrlKey || event.metaKey) || event.altKey) return []
  const key = event.key.toLowerCase()
  if (key === 'z') return [event.shiftKey ? 'redo' : 'undo']
  return key in EDITS ? [EDITS[key]] : []
}

/** What a key types, when it types anything: a character, or the end of a line. */
function typed(event: KeyboardEvent) {
  if (event.ctrlKey || event.metaKey || event.altKey) return ''
  if (event.key === 'Enter') return '\r'
  return event.key.length === 1 ? event.key : ''
}

/**
 * The browser of the server, live: what the agent sees, and a hand on it when the person takes
 * it. The hand is theirs to take only while no session is at work on the browser. Asked to
 * `signIn`, it takes the hand and the browser opens again for the person to sign in, once the
 * browser is free; `onSigningIn` says it did. `signingIn`: it is open for that now.
 */
export function BrowserView({
  onClose,
  signIn,
  signingIn,
  onSigningIn,
}: {
  onClose?: () => void
  signIn?: boolean
  signingIn?: boolean
  onSigningIn?: () => void
}) {
  const [state, setState] = useState<BrowserState>()
  // The picture is drawn on a board, whole or not at all: nothing shows while one arrives.
  const board = useRef<HTMLCanvasElement>(null)
  // How wide the picture is for its height: the shape the board keeps in the room it gets.
  const [shape, setShape] = useState<number>()
  // What the server said when it would not show the browser.
  const [failed, setFailed] = useState<string>()
  // Asking again is a new connection.
  const [attempt, setAttempt] = useState(0)
  // The person asked for the hand. It is theirs only while the browser is free.
  const [wanted, setWanted] = useState(false)
  const [address, setAddress] = useState<string>()
  const [scale, setScale] = useState(kept)
  const socket = useRef<WebSocket>(undefined)
  const moved = useRef(0)

  useEffect(() => {
    let retry: ReturnType<typeof setTimeout>
    let left = false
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
      const opened = api.browser()
      socket.current = opened
      // A new connection starts on the whole picture: say again what this viewer asked for.
      opened.onopen = () => kept() < 1 && opened.send(JSON.stringify({ type: 'scale', scale: kept() }))
      opened.onmessage = (message) => {
        if (typeof message.data === 'string') {
          const said = JSON.parse(message.data) as BrowserState | BrowserClipboard
          if (copied(said)) void copy(said.text)
          else setState(said)
          return
        }
        // Drawn, or not a picture at all: either way the next one may come. One at a time,
        // so a slow link shows the page as it is and not a queue of how it was.
        const seen = () => opened.readyState === WebSocket.OPEN && opened.send(JSON.stringify({ type: 'seen' }))
        void draw(message.data as Blob).then(seen, seen)
      }
      opened.onclose = (event) => {
        // 4404: this deployment opens no browser, or it would not start: not asked again by itself.
        if (event.code === 4404) setFailed(event.reason || NO_BROWSER)
        else if (!left) retry = setTimeout(connect, RETRY_MS)
      }
    }
    connect()
    return () => {
      left = true
      clearTimeout(retry)
      socket.current?.close()
    }
  }, [attempt])

  const send = useCallback((input: BrowserInput) => {
    if (socket.current?.readyState === WebSocket.OPEN) socket.current.send(JSON.stringify(input))
  }, [])
  const free = Boolean(state?.control)
  useEffect(() => {
    if (!signIn || !free) return
    // oxlint-disable-next-line react/set-state-in-effect -- the hand comes with what was asked of the browser
    setWanted(true)
    send({ type: 'sign_in' })
    onSigningIn?.()
  }, [signIn, free, send, onSigningIn])
  const hand = wanted && free
  const size = (next: number) => {
    setScale(next)
    try {
      localStorage.setItem(SCALE, String(next))
    } catch {
      // A browser that keeps nothing still does as told until it is closed.
    }
    send({ type: 'scale', scale: next })
  }
  const tab = state?.tabs.find(({ id }) => id === state.tab)
  const empty = state?.tab === ''
  const again = () => {
    setFailed(undefined)
    setAttempt((count) => count + 1)
  }

  /** Where on the page the pointer is, from 0 to 1 across its picture. */
  const place = (event: { clientX: number; clientY: number; currentTarget: Element }) => {
    const box = event.currentTarget.getBoundingClientRect()
    const within = (value: number) => Math.min(1, Math.max(0, value))
    return { x: within((event.clientX - box.left) / box.width), y: within((event.clientY - box.top) / box.height) }
  }
  const point = (kind: 'down' | 'up') => (event: PointerEvent<HTMLCanvasElement>) => {
    if (!hand) return
    event.preventDefault()
    if (kind === 'down') event.currentTarget.parentElement?.focus()
    send({ type: 'pointer', kind, ...place(event), button: BUTTONS[event.button] ?? 'left', clicks: Math.max(event.detail, 1) })
  }
  const key = (kind: 'down' | 'up') => (event: KeyboardEvent) => {
    if (!hand) return
    // Pasting is the browser's own gesture here: its text is sent whole by `onPaste`.
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'v') return
    event.preventDefault()
    const commands = kind === 'down' ? edits(event) : []
    send({
      type: 'key',
      kind,
      key: event.key,
      code: event.code,
      key_code: event.keyCode,
      text: kind === 'down' ? typed(event) : '',
      modifiers: modifiers(event),
      ...(commands.length > 0 && { commands }),
    })
  }
  const copySelected = () => {
    const key = { type: 'key', key: 'c', code: 'KeyC', key_code: 67, modifiers: 2 } as const
    send({ ...key, kind: 'down', commands: ['copy'] })
    send({ ...key, kind: 'up' })
  }

  return (
    <section aria-label={t('view.label')} className="flex min-h-0 min-w-0 flex-1 flex-col bg-background">
      <header className="flex shrink-0 flex-wrap items-center gap-1 border-b px-2 py-1.5">
        <button className={small} aria-label={t('view.back')} title={t('view.back')} disabled={!hand} onClick={() => send({ type: 'go', to: 'back' })}>
          <Icon name="arrow_back" className="text-[1.125rem]!" />
        </button>
        <button className={small} aria-label={t('view.forward')} title={t('view.forward')} disabled={!hand} onClick={() => send({ type: 'go', to: 'forward' })}>
          <Icon name="arrow_forward" className="text-[1.125rem]!" />
        </button>
        <button className={small} aria-label={t('view.reload')} title={t('view.reload')} disabled={!hand} onClick={() => send({ type: 'go', to: 'reload' })}>
          <Icon name="refresh" className="text-[1.125rem]!" />
        </button>
        <form
          className="min-w-32 flex-1"
          onSubmit={(event) => {
            event.preventDefault()
            if (address?.trim()) send({ type: 'go', to: 'address', url: address })
            setAddress(undefined)
          }}
        >
          <input
            aria-label={t('view.address')}
            className="h-7 w-full rounded-md border border-input bg-transparent px-2 font-mono text-base outline-none focus:border-ring/60 disabled:opacity-60 md:text-xs"
            // What the person is writing, or where the tab is.
            value={address ?? tab?.url ?? ''}
            disabled={!hand}
            onChange={(event) => setAddress(event.target.value)}
            onBlur={() => setAddress(undefined)}
          />
        </form>
        {state && state.tabs.length > 1 && (
          <Select value={state.tab} onValueChange={(id) => send({ type: 'tab', id })}>
            <SelectTrigger aria-label={t('view.tab')} className="h-7! max-w-40 min-w-0 gap-1 px-2 text-xs">
              <SelectValue />
            </SelectTrigger>
            <SelectContent position="popper" align="end">
              {state.tabs.map(({ id, title, url }) => (
                <SelectItem key={id} value={id}>
                  {title || url}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
        {tab && (
          <button
            className={small}
            aria-label={t('view.tab.close')}
            title={t('view.tab.close')}
            disabled={!hand}
            onClick={() => send({ type: 'close', id: tab.id })}
          >
            <Icon name="tab_close" className="text-[1.125rem]!" />
          </button>
        )}
        {state && state.tabs.length > 1 && (
          <button
            className={small}
            aria-label={t('view.tab.others')}
            title={t('view.tab.others')}
            disabled={!hand}
            onClick={() => state.tabs.forEach(({ id }) => id !== state.tab && send({ type: 'close', id }))}
          >
            <Icon name="tab_close_right" className="text-[1.125rem]!" />
          </button>
        )}
        <button className={small} aria-label={t('view.copy')} title={t('view.copy')} disabled={!hand} onClick={copySelected}>
          <Icon name="content_copy" className="text-[1.125rem]!" />
        </button>
        <Select value={String(scale)} onValueChange={(next) => size(Number(next))}>
          <SelectTrigger aria-label={t('view.scale')} title={t('view.scale')} className="h-7! min-w-0 gap-1 px-2 text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent position="popper" align="end">
            {SCALES.map((one) => (
              <SelectItem key={one} value={String(one)}>
                {one * 100} %
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Button
          size="sm"
          variant={hand ? 'default' : 'outline'}
          aria-pressed={wanted}
          disabled={!state?.control}
          title={state?.control ? undefined : t('view.busy')}
          onClick={() => setWanted(!wanted)}
        >
          <Icon name={hand ? 'visibility' : 'touch_app'} className="text-[1rem]!" />
          {t(hand ? 'view.release' : 'view.take')}
        </Button>
        {onClose && (
          <button className={small} aria-label={t('view.close')} title={t('view.close')} onClick={onClose}>
            <Icon name="close" className="text-[1.125rem]!" />
          </button>
        )}
      </header>
      <p className="flex shrink-0 items-center gap-2 border-b px-3 py-1 text-xs text-muted-foreground" role="status">
        {failed ? t(FAILURES[failed] ?? 'view.failed') : !state ? t('view.opening') : !state.control ? t('view.busy') : signingIn ? t('view.signing') : hand ? t('view.yours') : t('view.watching')}
        {failed && failed !== NO_BROWSER && (
          <Button size="xs" variant="outline" className="ml-auto" onClick={again}>
            {t('view.retry')}
          </Button>
        )}
      </p>
      <div
        // Takes the keys once the picture was pressed.
        tabIndex={hand ? 0 : -1}
        // A room that knows its own size: the board is as wide as it and the shape allow.
        className={cn('grid min-h-0 flex-1 place-items-center overflow-hidden bg-black outline-none [container-type:size]', hand && 'ring-primary/60 ring-inset focus:ring-2')}
        onKeyDown={key('down')}
        onKeyUp={key('up')}
        onPaste={(event) => hand && send({ type: 'text', text: event.clipboardData.getData('text') })}
      >
        <canvas
          ref={board}
          role="img"
          aria-label={tab?.title || t('view.label')}
          // All the room it can take without changing shape, so a press maps straight onto it.
          style={shape ? { width: `min(100cqw, 100cqh * ${shape})`, aspectRatio: shape } : undefined}
          className={cn('touch-none select-none', hand ? 'cursor-default' : 'cursor-not-allowed', (!shape || empty) && 'hidden')}
          onPointerDown={point('down')}
          onPointerUp={point('up')}
          onPointerMove={(event) => {
            // One a frame is as many as a page can use.
            if (!hand || moved.current) return
            const at = place(event)
            moved.current = requestAnimationFrame(() => {
              moved.current = 0
              send({ type: 'pointer', kind: 'move', ...at })
            })
          }}
          onWheel={(event) => hand && send({ type: 'wheel', ...place(event), dx: event.deltaX, dy: event.deltaY })}
          onContextMenu={(event) => event.preventDefault()}
        />
        {empty ? (
          <p className="max-w-xs px-4 text-center text-xs text-muted-foreground">{t(hand ? 'view.empty.yours' : 'view.empty')}</p>
        ) : (
          !shape && !failed && <Spinner className="size-5 text-muted-foreground" />
        )}
      </div>
      {hand && (
        // A phone has no keys until a field is touched: what is written here goes to the page.
        <form
          className="hidden shrink-0 gap-2 border-t p-2 pointer-coarse:flex"
          onSubmit={(event) => {
            event.preventDefault()
            const field = event.currentTarget.elements.namedItem('typed') as HTMLInputElement
            if (field.value) send({ type: 'text', text: field.value })
            field.value = ''
          }}
        >
          <input name="typed" aria-label={t('view.type')} placeholder={t('view.type')} className="h-9 min-w-0 flex-1 rounded-md border border-input bg-transparent px-2 text-base outline-none focus:border-ring/60" />
          <Button size="sm" type="submit">
            {t('view.send')}
          </Button>
        </form>
      )}
    </section>
  )
}
