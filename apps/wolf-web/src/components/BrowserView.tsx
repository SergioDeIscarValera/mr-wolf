import { useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { Icon } from '@/components/Icon'
import { PageDialog, PageList } from '@/components/PageAsks'
import { Spinner } from '@/components/Spinner'
import { Button } from '@/components/ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useHand } from '@/hooks/useHand'
import { NO_BROWSER, useRemote } from '@/hooks/useRemote'
import { useStored } from '@/hooks/useStored'
import { cn } from '@/lib/utils'
import { type Key, t } from '@/lib/i18n'

const FAILURES: Record<string, Key> = { [NO_BROWSER]: 'view.none', browser_busy: 'view.held' }
const small =
  'grid size-7 shrink-0 place-items-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-40 pointer-coarse:size-9'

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
  // The picture is drawn on a board, whole or not at all: nothing shows while one arrives.
  const board = useRef<HTMLCanvasElement>(null)
  const room = useRef<HTMLDivElement>(null)
  // The person asked for the hand. It is theirs only while the browser is free.
  const [wanted, setWanted] = useState(false)
  const [address, setAddress] = useState<string>()
  // Whether a phone shows its keyboard to write on the page.
  const [typing, setTyping] = useState(false)
  // In the hand of the person the page takes the size of its room, so it is read at its own.
  const [fits, setFits] = useStored('wolf.view.fit', true)
  const { state, shape, list, close, failed, again, send } = useRemote(board, room, wanted && fits)

  const free = Boolean(state?.control)
  useEffect(() => {
    if (!signIn || !free) return
    // oxlint-disable-next-line react/set-state-in-effect -- the hand comes with what was asked of the browser
    setWanted(true)
    send({ type: 'sign_in' })
    onSigningIn?.()
  }, [signIn, free, send, onSigningIn])
  const hand = wanted && free
  // Until it is answered the page does nothing else.
  const dialog = state?.dialog
  const drives = hand && !dialog
  const { page, field, focus, keys, copy } = useHand(drives, send, board)
  const tab = state?.tabs.find(({ id }) => id === state.tab)
  const empty = state?.tab === ''
  // All the room it can take without changing shape, so a press maps straight onto it.
  const size = shape ? { width: `min(100cqw, 100cqh * ${shape})`, aspectRatio: shape } : undefined
  return (
    <section aria-label={t('view.label')} className="flex min-h-0 min-w-0 flex-1 flex-col bg-background">
      <header className="flex shrink-0 flex-wrap items-center gap-1 border-b px-2 py-1.5">
        <button className={small} aria-label={t('view.back')} title={t('view.back')} disabled={!drives} onClick={() => send({ type: 'go', to: 'back' })}>
          <Icon name="arrow_back" className="text-[1.125rem]!" />
        </button>
        <button className={small} aria-label={t('view.forward')} title={t('view.forward')} disabled={!drives} onClick={() => send({ type: 'go', to: 'forward' })}>
          <Icon name="arrow_forward" className="text-[1.125rem]!" />
        </button>
        <button className={small} aria-label={t('view.reload')} title={t('view.reload')} disabled={!drives} onClick={() => send({ type: 'go', to: 'reload' })}>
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
            disabled={!drives}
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
        <button
          className={cn(small, 'hidden pointer-coarse:grid', typing && 'bg-accent text-foreground')}
          aria-label={t('view.keyboard')}
          title={t('view.keyboard')}
          aria-pressed={typing}
          disabled={!hand}
          onClick={() => {
            // The keyboard of a phone comes and goes with the focus, asked for by the finger itself.
            flushSync(() => setTyping(!typing))
            field.current?.blur()
            if (!typing) focus()
          }}
        >
          <Icon name="keyboard" className="text-[1.125rem]!" />
        </button>
        <button className={small} aria-label={t('view.copy')} title={t('view.copy')} disabled={!hand} onClick={copy}>
          <Icon name="content_copy" className="text-[1.125rem]!" />
        </button>
        <button
          className={cn(small, fits && 'bg-accent text-foreground')}
          aria-label={t('view.fit')}
          title={t('view.fit')}
          aria-pressed={fits}
          disabled={!hand}
          onClick={() => setFits((held) => !held)}
        >
          <Icon name="fit_screen" className="text-[1.125rem]!" />
        </button>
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
        ref={room}
        // A room that knows its own size: the board is as wide as it and the shape allow.
        className={cn('relative grid min-h-0 flex-1 place-items-center overflow-hidden bg-black [container-type:size]', hand && 'ring-primary/60 ring-inset focus-within:ring-2')}
      >
        <canvas
          ref={board}
          role="img"
          aria-label={tab?.title || t('view.label')}
          style={size}
          className={cn('[grid-area:1/1] touch-none select-none', hand ? 'cursor-default' : 'cursor-not-allowed', (!shape || empty) && 'hidden')}
          {...page}
          onContextMenu={(event) => event.preventDefault()}
        />
        {hand && (
          // Takes the keys once the picture was pressed, out of sight.
          <textarea
            ref={field}
            aria-label={t('view.type')}
            // A phone shows its keyboard only when asked to.
            inputMode={typing ? undefined : 'none'}
            autoCapitalize="none"
            autoComplete="off"
            autoCorrect="off"
            spellCheck={false}
            className="pointer-events-none absolute top-0 left-0 size-px resize-none overflow-hidden text-base opacity-0 outline-none"
            {...keys}
          />
        )}
        {drives && list && (
          <div style={size} className="pointer-events-none relative [grid-area:1/1]">
            <PageList
              list={list}
              onPick={(option) => send({ type: 'pick', option })}
              onClose={close}
              // The keys go back to the page.
              onClosed={focus}
            />
          </div>
        )}
        {dialog && (
          <PageDialog
            key={`${state.tab} ${dialog.kind} ${dialog.message}`}
            dialog={dialog}
            onAnswer={(accept, text) => send({ type: 'answer', accept, text })}
          />
        )}
        {empty ? (
          <p className="max-w-xs px-4 text-center text-xs text-muted-foreground">{t(hand ? 'view.empty.yours' : 'view.empty')}</p>
        ) : (
          !shape && !failed && <Spinner className="size-5 text-muted-foreground" />
        )}
      </div>
    </section>
  )
}
