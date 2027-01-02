import { useCallback, useEffect, useMemo, useState } from 'react'
import { type Side, Beside } from '@/components/Beside'
import { Chat } from '@/components/Chat'
import { CallView } from '@/components/CallView'
import { type Asking, Confirm } from '@/components/Confirm'
import { Icon } from '@/components/Icon'
import { Jobs } from '@/components/Jobs'
import { late } from '@/components/Late'
import { Logo, Wordmark } from '@/components/Logo'
import { Notices } from '@/components/Notices'
import { Recent } from '@/components/Recent'
import { Sidebar } from '@/components/Sidebar'
import { Spinner } from '@/components/Spinner'
import { UsageBar } from '@/components/UsageBar'
import type { Person, SessionChange, SessionInfo } from '@/contracts.gen'
import { useChoice } from '@/hooks/useChoice'
import { useAddress } from '@/hooks/useAddress'
import { forgetAnalytics, readAnalytics } from '@/hooks/useAnalytics'
import { forgetDraft } from '@/hooks/useDraft'
import { useKept } from '@/hooks/useKept'
import { reachMachine } from '@/hooks/useMachine'
import { onPhone, useFocus } from '@/hooks/useFocus'
import { useNotices } from '@/hooks/useNotices'
import { Crew } from '@/hooks/usePeople'
import { useTemporary } from '@/hooks/useTemporary'
import { useWorkspace } from '@/hooks/useWorkspace'
import type { Address, Board } from '@/lib/address'
import { api } from '@/lib/api'
import { type Call, dial } from '@/lib/call/dial'
import { prepareGreeting } from '@/lib/call/greeting'
import { Conversations } from '@/lib/conversations'
import { t } from '@/lib/i18n'
import { loadedTerminal, preloadTerminal } from '@/lib/terminal'
import { cn } from '@/lib/utils'
import { hasMicrophone } from '@/lib/voice/microphone'

const AnalyticsView = late(() => {
  // What it draws is asked for beside the code that draws it, not once that is here.
  void readAnalytics().catch(() => {})
  return import('@/components/analytics/AnalyticsView').then((module) => module.AnalyticsView)
})
const ControlView = late(() => import('@/components/control/ControlView').then((module) => module.ControlView))
const HealthView = late(() => import('@/components/health/HealthView').then((module) => module.HealthView))
const SettingsView = late(() => import('@/components/settings/SettingsView').then((module) => module.SettingsView))
const BrowserView = late(() => import('@/components/BrowserView').then((module) => module.BrowserView))

/** Asks for a board, and for what it shows, as the pointer reaches for its button. */
function reach(board: Exclude<Board, 'jobs'>) {
  if (board === 'analytics') return AnalyticsView.warm()
  if (board === 'settings') return SettingsView.warm()
  if (board === 'control') return ControlView.warm()
  HealthView.warm()
  reachMachine()
}

// As wide as the chat and what stands beside it are shown together.
const WIDE = '(min-width: 1024px)'

// How many conversations are kept to show at once when opened again.
const KEPT = 8

interface Props {
  /** Left out where the deployment has no login, as who came in is. */
  onLogout?: () => void
  person?: Person
}

export default function App({ onLogout, person }: Props) {
  const [conversations] = useState(() => new Conversations(KEPT))
  const { projects, sessions, jobs, usage, options, browser: extension, people, error, loaded, read, refresh } = useWorkspace()
  const crew = useMemo(() => ({ me: person && (people.find(({ id }) => id === person.id) ?? person), people }), [person, people])
  // Whoever comes in next does not see what this person was shown.
  useEffect(() => forgetAnalytics, [])
  const [selected, setSelected] = useState<string>()
  const notices = useNotices()
  const [noticing, setNoticing] = useState(false)
  const { offerable, start, leave } = notices
  const offer = useMemo(
    // What kept them from being turned on is said where they are.
    () => (offerable ? { onTake: () => void start().then((done) => done || setNoticing(true)), onLeave: leave } : undefined),
    [offerable, start, leave],
  )
  // A board takes the place of the chat while asked for.
  const [board, setBoard] = useState<Board>()
  const [focused, focus] = useFocus()
  useEffect(() => {
    if (board !== 'control') focus(false)
  }, [board, focus])
  // What stands beside the chat when wide and over it when narrow: the browser the selected
  // session works on, or its terminal.
  const [side, setSide] = useState<Side>()
  // The terminal stays drawn while the browser is looked at, so it shows what it showed.
  const [terminal, setTerminal] = useState(false)
  // The emulator of the terminal weighs more than the rest of the screen: it comes when asked
  // for, and no Suspense holds it back once it is here.
  const [TerminalView, setTerminalView] = useState(loadedTerminal)
  useEffect(() => {
    if (terminal && !TerminalView) void preloadTerminal().then((loaded) => setTerminalView(() => loaded))
  }, [terminal, TerminalView])
  // A command for the prompt of the terminal, and text for the message to the session; `n`
  // tells one request from the next, even of the same text.
  const [command, setCommand] = useState<{ text: string; n: number }>()
  const [draft, setDraft] = useState<{ text: string; n: number }>()
  const [failure, setFailure] = useState<string>()
  // On a narrow screen the sessions and projects are a drawer: whether it is out.
  const [menu, setMenu] = useState(false)
  // On a wide one they stand beside the chat, until put away.
  const [folded, setFolded] = useKept('wolf.sidebar.folded')
  const [call, setCall] = useState<Call>()
  const [callFolded, setCallFolded] = useState(false)
  // One call at a time, and none once the person is gone.
  useEffect(() => () => call?.hangUp(), [call])
  const endCall = useCallback(() => setCall(undefined), [])
  const ring = (project: string | null) => {
    if (call?.project !== project || call.shown().phase === 'over') setCall(dial(project))
    setCallFolded(false)
    setMenu(false)
  }
  const callable = Boolean(options?.calls) && hasMicrophone()
  useEffect(() => {
    if (callable && !call) prepareGreeting()
  }, [callable, call])
  const show = useCallback((next: Side) => {
    setSide(next)
    if (next === 'terminal') setTerminal(true)
    setBoard(undefined)
    setMenu(false)
  }, [])
  const watch = useCallback(() => show('browser'), [show])
  // The person asked to sign the browser in: done by its view once the browser is free.
  const [signIn, setSignIn] = useState(false)
  const signInNow = useCallback(() => {
    setSignIn(true)
    show('browser')
  }, [show])
  const signingIn = useCallback(() => setSignIn(false), [])
  const type = useCallback(
    (text?: string) => {
      show('terminal')
      if (text) setCommand((last) => ({ text, n: (last?.n ?? 0) + 1 }))
    },
    [show],
  )
  const send = useCallback((text: string) => {
    if (!text) return
    setDraft((last) => ({ text: `\`\`\`\n${text}\n\`\`\``, n: (last?.n ?? 0) + 1 }))
    // Narrow, the chat is under the terminal: it comes back, with the message to read over.
    if (!window.matchMedia(WIDE).matches) setSide(undefined)
  }, [])
  const session = sessions.find(({ id }) => id === selected)
  const archived = Boolean(
    session && (session.archived || projects.some(({ name, archived }) => archived && name === session.project)),
  )
  const temporary = session?.project === null && !board ? session : undefined
  const [asking, setAsking] = useState<Asking>()
  // Only a session that drives the browser of the server has it to show.
  const watchable = Boolean(session && options?.watchable && session.browser === options.browser)
  // Its agent cannot drive it while its Claude extension is signed out, unless it is already open
  // for the person to sign in.
  const signedOut = watchable && extension?.signed_in === false && !extension.signing_in
  const pick = (id?: string) => {
    setSelected(id)
    setBoard(undefined)
    setSide(undefined)
    setTerminal(false)
    setCommand(undefined)
    setDraft(undefined)
    setCallFolded(true)
  }
  // What the last session was set to is what the next one starts on.
  const { model, effort, browser, choose } = useChoice(options)

  /** Says whether it was done: what failed is shown, and nothing more follows from it. */
  const run = (action: () => Promise<void>) =>
    action().then(
      () => {
        setFailure(undefined)
        return true
      },
      (thrown: Error) => {
        setFailure(thrown.message)
        return false
      },
    )
  const open = (project: string | null, show: (id: string) => void) =>
    run(async () => {
      const opened = await api.open({ project, model: model?.id, effort, browser })
      await refresh()
      show(opened.id)
    })
  const moved = useAddress(
    board ? { board } : temporary ? { project: null } : session ? { project: session.project, session: session.id } : {},
    loaded,
    (asked: Address) => {
      setBoard(asked.board)
      if (asked.board) return
      const found = sessions.find(({ id, project }) => id === asked.session && project === asked.project)
      if (found) return pick(found.id)
      // A project alone asks for a new session of it, as its New session does.
      const known = asked.project === null || projects.some(({ name, archived }) => name === asked.project && !archived)
      if (known && !asked.session) return open(asked.project ?? null, pick)
      // Nothing there: the start, with whatever else the person has open left as it is.
      setSelected(undefined)
    },
    () => read('sessions'),
  )
  const select = (id?: string) => {
    moved()
    pick(id)
    setMenu(false)
  }
  const close = (id: string) =>
    run(async () => {
      await api.close(id)
      forgetDraft(id)
      conversations.forget(id)
      await refresh()
    })
  useTemporary(temporary?.id, (id) => {
    if (sessions.some((held) => held.id === id)) void close(id)
  })
  /** Goes on with `next`, which leaves the chat shown: asked first when that would cut its work. */
  const leaving = (next: () => void) =>
    temporary?.state === 'busy' || temporary?.background
      ? setAsking({
          title: t('temporary.leave.title'),
          body: t('temporary.leave.body'),
          action: t('temporary.leave'),
          onConfirm: next,
        })
      : next()
  const turnTo = (shown: Board) =>
    leaving(() => {
      moved()
      setBoard(shown)
      if (shown === 'control' && onPhone()) focus(true)
      setSide(undefined)
      setMenu(false)
      setCallFolded(true)
    })
  const toggleTemporary = () =>
    leaving(() => {
      if (!temporary) return void open(null, select)
      select()
    })
  /** A temporary chat is closed, and the notices stopped, while the person may still ask for it. */
  const logout = async (out: () => void) => {
    if (temporary) await close(temporary.id)
    await notices.stop()
    out()
  }
  const change = useCallback(
    (id: string, next: SessionChange) => {
      choose({
        model: next.model ?? undefined,
        effort: next.effort ?? undefined,
        browser: next.browser ?? undefined,
      })
      void api.change(id, next).then(
        () => refresh(),
        (thrown: Error) => setFailure(thrown.message),
      )
    },
    [choose, refresh],
  )
  const restore = useCallback(
    (shelved: SessionInfo) => {
      const project = projects.find(({ name }) => name === shelved.project)
      const restoring = [
        ...(shelved.archived ? [api.change(shelved.id, { archived: false })] : []),
        ...(project?.archived ? [api.changeProject(project.name, { archived: false })] : []),
      ]
      void Promise.all(restoring).then(
        () => refresh(),
        (thrown: Error) => setFailure(thrown.message),
      )
    },
    [projects, refresh],
  )
  /** Any change to the projects, then the list as the server now has it. */
  const shelve = (change: () => Promise<unknown>) =>
    run(async () => {
      await change().finally(refresh)
    })

  const problem = failure ?? error
  const calling = call && (
    <CallView call={call} sessions={sessions} folded={callFolded} onFold={setCallFolded} onSelect={select} onClose={endCall} />
  )
  const page = (
    <div className="flex h-(--screen) flex-col pt-[env(safe-area-inset-top)] pr-[env(safe-area-inset-right)] pl-[env(safe-area-inset-left)]">
      <header className={cn('flex h-12 shrink-0 items-center gap-2 border-b px-2 sm:px-4 cramped:hidden', focused && 'hidden')}>
        <button
          aria-label={t('app.menu')}
          aria-expanded={menu}
          className="grid size-9 place-items-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring docked:hidden"
          onClick={() => setMenu(!menu)}
        >
          <Icon name={menu ? 'close' : 'menu'} className="text-[1.375rem]!" />
        </button>
        <button
          aria-label={t(folded ? 'app.unfold' : 'app.fold')}
          title={t(folded ? 'app.unfold' : 'app.fold')}
          aria-expanded={!folded}
          className="hidden size-8 place-items-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring docked:grid"
          onClick={() => setFolded(!folded)}
        >
          <Icon name={folded ? 'left_panel_open' : 'left_panel_close'} className="text-[1.25rem]!" />
        </button>
        <Logo className="size-7" />
        <h1 className="text-[1.0625rem] max-sm:sr-only">
          <Wordmark />
        </h1>
        {problem && (
          <p role="alert" className="ml-2 flex min-w-0 items-center gap-1.5 text-xs text-destructive sm:ml-4">
            <Icon name="error" className="text-[1rem]!" />
            <span className="truncate" title={problem}>
              {problem}
            </span>
          </p>
        )}
        <div className="ml-auto flex shrink-0 items-center gap-2 sm:gap-4">
          <UsageBar status={usage} />
          {callable && (
            <button
              aria-label={t('call.general')}
              title={t('call.general')}
              className="grid size-9 place-items-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring md:size-7"
              onClick={() => ring(null)}
            >
              <Icon name="call" className="text-[1.125rem]!" />
            </button>
          )}
          <button
            aria-label={t('temporary.title')}
            title={t(temporary ? 'temporary.leave' : 'temporary.hint')}
            aria-pressed={Boolean(temporary)}
            className={cn(
              'grid size-9 place-items-center rounded-md outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring md:size-7',
              temporary ? 'bg-accent text-primary' : 'text-muted-foreground',
            )}
            onClick={toggleTemporary}
          >
            <Icon name="chat_dashed" className="text-[1.125rem]!" />
          </button>
        </div>
      </header>
      {callFolded && calling}
      <div className="relative flex min-h-0 flex-1 overflow-x-clip">
        {!callFolded && calling}
        {menu && (
          <button
            aria-label={t('app.menu.close')}
            className="absolute inset-0 z-30 bg-black/60 docked:hidden"
            onClick={() => setMenu(false)}
          />
        )}
        <Sidebar
          open={menu}
          folded={folded}
          projects={projects}
          sessions={sessions}
          selected={board ? undefined : selected}
          jobs={jobs.length}
          board={board}
          onReach={reach}
          onBoard={turnTo}
          onSelect={(id) => leaving(() => select(id))}
          onOpen={(project) =>
            leaving(() => {
              setMenu(false)
              void open(project, select)
            })
          }
          onCall={callable ? ring : undefined}
          onClose={(id) => void close(id)}
          onCreate={(name) => void shelve(() => api.createProject(name))}
          onRename={(name, next) => shelve(() => api.changeProject(name, { name: next }))}
          onDelete={(name) => void shelve(() => api.deleteProject(name))}
          onArchive={(name, archived) => void shelve(() => api.changeProject(name, { archived }))}
          onRenameSession={(id, title) => void shelve(() => api.change(id, { title }))}
          onArchiveSession={(id, archived) => void shelve(() => api.change(id, { archived }))}
          noticed={notices.on}
          onNotices={() => {
            setMenu(false)
            setNoticing(true)
          }}
          onLogout={onLogout && (() => leaving(() => void logout(onLogout)))}
        />
        {board === 'control' ? (
          <ControlView
            projects={projects}
            sessions={sessions}
            options={options}
            conversations={conversations}
            onSelect={select}
            onChange={change}
            onHealth={() => turnTo('health')}
            focused={focused}
            onFocus={focus}
          />
        ) : board === 'health' ? (
          <HealthView sessions={sessions} onSelect={select} />
        ) : board === 'analytics' ? (
          <AnalyticsView />
        ) : board === 'settings' ? (
          <SettingsView options={options} usage={usage} />
        ) : board === 'jobs' ? (
          <Jobs
            jobs={jobs}
            sessions={sessions}
            onSelect={select}
            options={options}
            onChange={(job, change) => void shelve(() => api.changeJob(job.id, change))}
            onDelete={(job) => void shelve(() => api.deleteJob(job.id))}
          />
        ) : session ? (
          <div className={cn('min-w-0 flex-1', side ? 'hidden lg:flex' : 'flex')}>
            <Chat
              key={session.id}
              session={session}
              options={options}
              onChange={change}
              onTurn={refresh}
              onWatch={watchable && side !== 'browser' ? watch : undefined}
              onSignIn={signedOut && !signIn ? signInNow : undefined}
              onTerminal={options?.terminal ? type : undefined}
              draft={draft}
              archived={archived}
              onRestore={restore}
              conversations={conversations}
              offer={offer}
            />
          </div>
        ) : (
          <main className="grid min-w-0 flex-1 grid-cols-[minmax(0,1fr)] place-items-center overflow-y-auto p-6">
            <div className="w-full max-w-sm text-center">
              <p className="text-[clamp(2rem,9vw,3.25rem)]">
                <Wordmark />
              </p>
              <p className="mt-4 text-base text-foreground">{t('app.tagline')}</p>
              <p className="mt-1 text-muted-foreground">
                {t('app.empty')}
              </p>
              <button
                className="mt-5 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background docked:hidden"
                onClick={() => setMenu(true)}
              >
                {t('app.pick')}
              </button>
              <Recent projects={projects} sessions={sessions} onSelect={select} />
            </div>
          </main>
        )}
        {side && session && !board && (
          <div className="flex min-w-0 flex-1 flex-col lg:border-l">
            <Beside
              tabs={[...(watchable ? (['browser'] as const) : []), ...(options?.terminal ? (['terminal'] as const) : [])]}
              shown={side}
              onShow={show}
              onClose={() => setSide(undefined)}
            />
            {side === 'browser' && <BrowserView signIn={signIn} signingIn={extension?.signing_in} onSigningIn={signingIn} />}
            {terminal && (
              <div className={cn('min-h-0 flex-1', side === 'terminal' ? 'flex' : 'hidden')}>
                {TerminalView ? (
                  <TerminalView session={session.id} command={command} onSend={send} />
                ) : (
                  <Spinner className="m-auto size-5 text-muted-foreground" />
                )}
              </div>
            )}
          </div>
        )}
      </div>
      <Notices open={noticing} onClose={() => setNoticing(false)} notices={notices} />
      <Confirm asking={asking} onDone={() => setAsking(undefined)} />
    </div>
  )
  return <Crew value={crew}>{page}</Crew>
}
