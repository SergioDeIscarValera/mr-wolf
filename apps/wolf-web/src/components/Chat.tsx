import { type ReactNode, memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Composer } from '@/components/Composer'
import { ContextLeft } from '@/components/ContextLeft'
import { Elapsed } from '@/components/Elapsed'
import { Button } from '@/components/ui/button'
import { Icon } from '@/components/Icon'
import { SessionPanel } from '@/components/SessionPanel'
import { SessionPath } from '@/components/SessionPath'
import { Spinner } from '@/components/Spinner'
import { TaskCall } from '@/components/Tasks'
import { TranscriptItem } from '@/components/TranscriptItem'
import { BrowserPick } from '@/components/BrowserPick'
import { Thinking } from '@/components/Thinking'
import type { Command, Options, RewindRequest, SessionChange, SessionInfo, VersionRequest } from '@/contracts.gen'
import { useKept } from '@/hooks/useKept'
import { useSession } from '@/hooks/useSession'
import { api } from '@/lib/api'
import type { Conversations } from '@/lib/conversations'
import { t } from '@/lib/i18n'
import { watchNear } from '@/lib/near'
import { placeOf } from '@/lib/place'
import { browsing } from '@/lib/transcript'
import { cn } from '@/lib/utils'

interface Props {
  session: SessionInfo
  options?: Options
  onChange: (id: string, change: SessionChange) => void
  /** The session began or ended a turn: for a list that shows it. */
  onTurn?: () => void
  /** Set when this session holds the browser the server opens: the way to see it. */
  onWatch?: () => void
  /** Set when the browser this session drives is signed out of Claude: the way to sign it in. */
  onSignIn?: () => void
  /** Set when the session has a terminal: opens it, with a command at its prompt when given. */
  onTerminal?: (command?: string) => void
  /** Text for the message to the session, from elsewhere; `n` changes with each. */
  draft?: { text: string; n: number }
  /** The session or its project is archived: it is read, not written to, until brought back. */
  archived?: boolean
  onRestore?: (session: SessionInfo) => void
  /** Where the conversations read last are kept, to show this one at once when opened again. */
  conversations?: Conversations
  /** Set while this device was not offered notices yet: what to do when they are taken, or not. */
  offer?: { onTake: () => void; onLeave: () => void }
  /** Set where the chat is one among others: what its header offers in place of its own buttons. */
  tools?: ReactNode
  /** Nobody came here to write to this one: it does not take the focus. */
  unasked?: boolean
}

const NEAR_PX = 80
// How long after the reader moved the chat a move of it is still theirs: a flick keeps going.
const HAND_MS = 1000
// How long the button to the end stays after the last move: then it is over what is being read.
const REST_MS = 1500
// A long session is drawn from its end: the rest comes a page at a time, as the reader goes up.
const PAGE = 60
// How often, in ms, a person writing says so: under the minute the server keeps an engine.
const WAKE_EVERY = 30_000

/** One session: its transcript and the box to answer it. Key it by the session id. */
export const Chat = memo(function Chat({ session, options, onChange, onTurn, onWatch, onSignIn, onTerminal, draft, archived, onRestore, conversations, offer, tools, unasked }: Props) {
  const { transcript, dropped, loaded } = useSession(session.id, conversations)
  const { items, queue, versions, busy, since, last, context, tasks, gauges } = transcript
  // Settings change between turns: not while one runs, nor while a message waits for one.
  const settled = !busy && queue.length === 0
  const rewritable = settled && !archived
  const running = tasks.some((task) => !task.outcome)
  const [shown, setShown] = useState(PAGE)
  const [answered, setAnswered] = useState<string[]>([])
  const [error, setError] = useState<string>()
  const scroller = useRef<HTMLDivElement>(null)
  const following = useRef(true)
  // How far down the chat was when it last moved, and when the reader last had a hand on it.
  const was = useRef(0)
  const touched = useRef(-Infinity)
  const held = useRef(false)
  const touch = () => {
    touched.current = performance.now()
  }
  const web = useMemo(() => browsing(items), [items])
  // Only what was said, without the tools it took: for whoever wants the answer, not the work.
  const [quiet, setQuiet] = useKept('wolf.quiet')
  const read = useMemo(() => (quiet ? items.filter(({ kind }) => kind !== 'tool') : items), [items, quiet])
  // Only the answer offers to be said aloud, and only once it is whole.
  const aloud = options?.speech && !busy ? read.findLast(({ kind }) => kind === 'text')?.seq : undefined
  // The newest there was when the reader left the end: unset while they are at it.
  const [left, setLeft] = useState<number>()
  const away = left !== undefined
  // The button to the end is there for a reader on the move, and stays under a pointer.
  const [moving, setMoving] = useState(false)
  const resting = useRef<number>(undefined)
  const toEnd = useRef<HTMLButtonElement>(null)
  const move = () => {
    clearTimeout(resting.current)
    setMoving(true)
    resting.current = window.setTimeout(() => (toEnd.current?.matches(':hover') ? move() : setMoving(false)), REST_MS)
  }
  useEffect(() => () => clearTimeout(resting.current), [])
  const newer = away ? read.findIndex(({ seq }) => seq > left) : -1
  // What is said meanwhile adds to what is drawn, or it would push out what is being read.
  const drawn = shown + (newer < 0 ? 0 : read.length - newer)
  // What the session has beside its chat stays out of the way until it is asked for.
  const [panel, setPanel] = useState(false)
  const [opened, setOpened] = useState<string>()
  const close = () => {
    setPanel(false)
    setOpened(undefined)
  }
  const started = useMemo(() => new Map(tasks.flatMap((task) => (task.call ? [[task.call, task]] : []))), [tasks])

  // Follow the newest event, unless the reader scrolled up to read.
  const follow = useCallback(() => {
    const box = scroller.current
    if (box && following.current) box.scrollTop = box.scrollHeight
  }, [])
  useEffect(follow, [last, follow])
  const end = useCallback(() => {
    following.current = true
    setLeft(undefined)
    follow()
  }, [follow])

  // What came before is drawn above what is being read, which stays where it was: not every
  // browser sees to that by itself.
  const earlier = useRef<HTMLButtonElement>(null)
  const reading = useRef<{ item: Element; top: number }>(undefined)
  const more = useCallback(() => {
    const item = earlier.current?.nextElementSibling
    if (item) reading.current = { item, top: item.getBoundingClientRect().top }
    setShown((count) => count + PAGE)
  }, [])
  useLayoutEffect(() => {
    const kept = reading.current
    reading.current = undefined
    if (kept && scroller.current) scroller.current.scrollTop += kept.item.getBoundingClientRect().top - kept.top
  }, [shown])
  useEffect(() => {
    if (away && earlier.current) return watchNear(earlier.current, more)
  }, [away, more, shown])

  // What is said grows after it is drawn too: a picture loads, a font arrives, the chat gets
  // narrower or lower. The reader who was at the end stays at the end.
  const said = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!said.current || typeof ResizeObserver === 'undefined') return
    const grown = new ResizeObserver(follow)
    grown.observe(said.current)
    if (scroller.current) grown.observe(scroller.current)
    return () => grown.disconnect()
  }, [follow])

  // The list of sessions shows who is busy: tell it when that changes here.
  useEffect(() => {
    onTurn?.()
  }, [busy, onTurn])

  const settle = useCallback(
    (done: Promise<void>) =>
      done.then(
        () => setError(undefined),
        (thrown: Error) => setError(thrown.message),
      ),
    [],
  )
  const send = useCallback((command: Command) => settle(api.send(session.id, command)), [session.id, settle])
  // The server lets go of an engine left alone for a minute, and one takes a moment to start
  // again: it starts while the person writes, and is kept up while they go on.
  const woken = useRef(-Infinity)
  const wake = () => {
    if (busy || performance.now() - woken.current < WAKE_EVERY) return
    woken.current = performance.now()
    api.wake(session.id).catch(() => undefined)
  }
  // The same function on every draw, so an item that did not change is not drawn again.
  const answer = useCallback(
    (requestId: string, allow: boolean) => {
      setAnswered((ids) => [...ids, requestId])
      void send({ type: 'permission.answer', request_id: requestId, allow })
    },
    [send],
  )
  const rewind = useCallback(
    (request: RewindRequest) => {
      end()
      void settle(api.rewind(session.id, request))
    },
    [end, session.id, settle],
  )
  const version = useCallback(
    (request: VersionRequest) => void settle(api.version(session.id, request)),
    [session.id, settle],
  )
  const reply = useCallback(
    (requestId: string, answers: Record<string, string>) =>
      void send({ type: 'question.answer', request_id: requestId, answers }),
    [send],
  )

  const temporary = session.project === null

  return (
    <div className="relative flex min-w-0 flex-1">
    <section aria-label={t('chat.label', { project: placeOf(session) })} className="flex min-w-0 flex-1 flex-col">
      <header className="flex h-11 shrink-0 items-center gap-2 border-b pr-2 pl-4">
        <SessionPath session={session} />
        <span className="ml-auto flex shrink-0 items-center gap-1 text-xs text-muted-foreground">
          {context && <ContextLeft gauge={context} className="px-1.5" />}
          {dropped && (
            <span className="flex items-center gap-1.5 text-warning">
              <Spinner className="size-3 text-warning" />
              {t('chat.reconnecting')}
            </span>
          )}
          {tools ?? (
            <>
              <button
                aria-label={t('chat.work')}
                title={t('chat.work')}
                aria-pressed={!quiet}
                className={cn(
                  'grid size-8 place-items-center rounded-md outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring',
                  !quiet && 'text-foreground',
                )}
                onClick={() => setQuiet(!quiet)}
              >
                <Icon name="terminal" className="text-[1.125rem]!" />
              </button>
              <button
                aria-label={t(panel ? 'panel.close' : 'panel.open')}
                aria-expanded={panel}
                className="relative grid size-8 place-items-center rounded-md outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
                onClick={() => (panel ? close() : setPanel(true))}
              >
                <Icon name={panel ? 'right_panel_close' : 'right_panel_open'} className="text-[1.125rem]!" />
                {/* The agent is on the web, or has work going beside it: here is where that is seen. */}
                {((onWatch && web) || running) && !panel && (
                  <span className="absolute top-1 right-1 size-2 rounded-full bg-primary" />
                )}
              </button>
            </>
          )}
        </span>
      </header>

      <div
        ref={scroller}
        // Among others it changes in its place: what is said comes in, and nothing travels.
        className={cn('min-h-0 flex-1 overflow-y-auto', tools && 'duration-150 fade-in-0 motion-safe:animate-in')}
        onScroll={({ currentTarget: box }) => {
          // Only a reader who goes up stops it following. Being short of the end is no reason,
          // nor is moving up: what was said grows and shrinks under the chat as it loads.
          const byHand = held.current || performance.now() - touched.current < HAND_MS
          if (box.scrollHeight - box.scrollTop - box.clientHeight < NEAR_PX) {
            following.current = true
            setLeft(undefined)
          } else {
            if (byHand && box.scrollTop < was.current) {
              following.current = false
              setLeft((newest) => newest ?? read.at(-1)?.seq ?? 0)
            }
            move()
          }
          was.current = box.scrollTop
        }}
        // A wheel turned down is not a reader going up, though the browser, still easing to
        // the end there was, pulls the chat back from the end there is now.
        onWheel={({ deltaY }) => {
          if (deltaY < 0) touch()
        }}
        onTouchMove={touch}
        onKeyDown={touch}
        // The bar at its side, dragged.
        onPointerDown={() => {
          held.current = true
        }}
        onPointerUp={() => {
          held.current = false
          touch()
        }}
      >
        <div ref={said} className="mx-auto flex min-h-full max-w-3xl flex-col gap-4 px-3 py-5 sm:px-4 sm:py-6">
          {!loaded && (
            <p role="status" className="m-auto flex items-center gap-2 text-muted-foreground">
              <Spinner className="size-4" />
              {t('chat.loading')}
            </p>
          )}
          {loaded && items.length === 0 && (
            <div className="m-auto text-center text-muted-foreground">
              <p className="text-sm text-foreground">{t(temporary ? 'temporary.empty.title' : 'chat.empty.title')}</p>
              <p>{temporary ? t('temporary.empty.body') : t('chat.empty.body', { project: placeOf(session) })}</p>
            </div>
          )}
          {read.length > drawn && (
            <button
              ref={earlier}
              className="mx-auto rounded-md px-3 py-1 text-xs text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
              onClick={more}
            >
              {t('chat.earlier')}
            </button>
          )}
          {read.slice(-drawn).map((item) => {
            const task = item.kind === 'tool' ? started.get(item.call.call_id) : undefined
            return task ? (
              <TaskCall
                key={item.seq}
                task={task}
                gauge={task.call ? gauges[task.call] : undefined}
                onOpen={() => {
                  setOpened(task.id)
                  setPanel(true)
                }}
              />
            ) : (
              <TranscriptItem
                key={item.seq}
                session={session.id}
                item={item}
                answered={item.kind === 'permission' && answered.includes(item.request.request_id)}
                onAnswer={answer}
                onReply={reply}
                onTerminal={onTerminal}
                offered={item.seq === aloud}
                versions={item.kind === 'prompt' && item.id ? versions[item.id] : undefined}
                onRewind={rewritable ? rewind : undefined}
                onVersion={rewritable ? version : undefined}
              />
            )
          })}
          {busy && (
            <p className="flex items-center gap-2 text-xs text-muted-foreground">
              <Spinner className="size-3.5" />
              {t('chat.working')}
              {since !== undefined && (
                <>
                  <span aria-hidden>·</span>
                  <Elapsed since={since} />
                </>
              )}
            </p>
          )}
          {queue.map((item) => (
            <TranscriptItem
              key={item.seq}
              session={session.id}
              item={item}
              answered={false}
              onAnswer={answer}
              onReply={reply}
              queued
            />
          ))}
        </div>
      </div>

      <div className="relative mx-auto w-full max-w-3xl px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:px-4 sm:pb-4">
        {away && (
          <button
            ref={toEnd}
            aria-label={t(newer < 0 ? 'chat.end' : 'chat.end.new')}
            title={t(newer < 0 ? 'chat.end' : 'chat.end.new')}
            // Out of sight it is still there for the keyboard and for a screen reader.
            className={cn(
              'absolute bottom-full left-1/2 z-10 mb-3 grid size-9 -translate-x-1/2 place-items-center rounded-full border bg-card text-muted-foreground shadow-lg transition-opacity duration-200 outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:size-11',
              !moving && 'pointer-events-none opacity-0 focus-visible:pointer-events-auto focus-visible:opacity-100',
            )}
            onClick={end}
          >
            <Icon name="arrow_downward" />
            {newer >= 0 && <span className="absolute top-0 right-0 size-2.5 rounded-full bg-primary" />}
          </button>
        )}
        {offer && busy && (
          <div role="status" className="mb-2 flex items-center gap-2 rounded-lg border bg-card py-1.5 pr-1.5 pl-3 text-sm">
            <Icon name="notifications" className="text-[1.125rem]! text-primary" />
            <p className="min-w-0 flex-1">{t('notices.offer')}</p>
            <Button size="sm" onClick={offer.onTake}>
              {t('notices.offer.take')}
            </Button>
            <Button size="icon-sm" variant="ghost" aria-label={t('notices.offer.leave')} onClick={offer.onLeave}>
              <Icon name="close" className="text-[1.125rem]!" />
            </Button>
          </div>
        )}
        {onSignIn && (
          <div role="alert" className="mb-2 flex items-center gap-3 rounded-lg border border-primary/40 bg-primary/10 px-3 py-2 text-sm">
            <Icon name="login" className="text-primary" />
            <p className="min-w-0 flex-1">{t('chat.signed_out')}</p>
            <Button size="sm" onClick={onSignIn}>
              {t('chat.sign_in')}
            </Button>
          </div>
        )}
        {error && (
          <p role="alert" className="mb-2 flex items-center gap-2 text-xs text-destructive">
            <Icon name="error" className="text-[1rem]!" />
            {error}
          </p>
        )}
        {archived ? (
          <div role="status" className="flex items-center gap-3 rounded-xl border bg-card px-3 py-2.5 text-sm">
            <Icon name="inventory_2" className="text-muted-foreground" />
            <p className="min-w-0 flex-1 text-muted-foreground">{t('chat.archived')}</p>
            <Button size="sm" variant="outline" onClick={() => onRestore?.(session)}>
              <Icon name="unarchive" className="text-[1rem]!" />
              {t('side.restore')}
            </Button>
          </div>
        ) : (
          <Composer
            session={temporary ? undefined : session.id}
            busy={busy}
            loading={!loaded}
            voice={options?.voice}
            draft={draft}
            unasked={unasked}
            controls={
              <>
                <Thinking
                  of={session.id}
                  options={options}
                  model={session.model}
                  effort={session.effort}
                  disabled={!settled}
                  onChange={(change) => onChange(session.id, change)}
                />
                <BrowserPick
                  options={options}
                  browser={session.browser ?? ''}
                  disabled={!settled}
                  onChange={(browser) => onChange(session.id, { browser })}
                />
              </>
            }
            onAttach={(file) => api.attach(session.id, file)}
            onPrompt={(text, media) => {
              // Whoever writes is done reading: what they said, and its answer, is at the end.
              end()
              void send({ type: 'prompt', text, media })
            }}
            onStop={() => void send({ type: 'cancel' })}
            onWrite={wake}
          />
        )}
      </div>
    </section>
    {panel && (
      <SessionPanel
        session={session.id}
        transcript={transcript}
        web={web}
        opened={opened}
        over={Boolean(tools)}
        onOpen={setOpened}
        onClose={close}
        onTerminal={
          onTerminal &&
          (() => {
            close()
            onTerminal()
          })
        }
        onWatch={
          onWatch &&
          (() => {
            close()
            onWatch()
          })
        }
      />
    )}
    </div>
  )
})
