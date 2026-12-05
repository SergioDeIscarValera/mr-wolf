import { useCallback, useState } from 'react'
import { BrowserView } from '@/components/BrowserView'
import { Chat } from '@/components/Chat'
import { Icon } from '@/components/Icon'
import { Jobs } from '@/components/Jobs'
import { Logo, Wordmark } from '@/components/Logo'
import { Sidebar } from '@/components/Sidebar'
import { UsageBar } from '@/components/UsageBar'
import type { SessionChange } from '@/contracts.gen'
import { useChoice } from '@/hooks/useChoice'
import { useKept } from '@/hooks/useKept'
import { useWorkspace } from '@/hooks/useWorkspace'
import { api } from '@/lib/api'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

export default function App({ onLogout }: { onLogout?: () => void }) {
  const { projects, sessions, jobs, usage, options, error, refresh } = useWorkspace()
  const [selected, setSelected] = useState<string>()
  // The list of jobs takes the place of the chat while it is asked for.
  const [listing, setListing] = useState(false)
  // The browser the selected session works on, beside the chat when wide and over it when narrow.
  const [watching, setWatching] = useState(false)
  const [failure, setFailure] = useState<string>()
  // On a narrow screen the sessions and projects are a drawer: whether it is out.
  const [menu, setMenu] = useState(false)
  // On a wide one they stand beside the chat, until put away.
  const [folded, setFolded] = useKept('wolf.sidebar.folded')
  const watch = useCallback(() => {
    setWatching(true)
    setListing(false)
    setMenu(false)
  }, [])
  const session = sessions.find(({ id }) => id === selected)
  const select = (id: string) => {
    setSelected(id)
    setListing(false)
    setWatching(false)
    setMenu(false)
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
  const open = (project: string) =>
    run(async () => {
      const opened = await api.open({ project, model: model?.id, effort, browser })
      await refresh()
      select(opened.id)
    })
  const close = (id: string) =>
    run(async () => {
      await api.close(id)
      await refresh()
    })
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
  /** Any change to the projects, then the list as the server now has it. */
  const shelve = (change: () => Promise<unknown>) =>
    run(async () => {
      await change().finally(refresh)
    })

  const problem = failure ?? error
  return (
    <div className="flex h-(--screen) flex-col">
      <header className="flex h-12 shrink-0 items-center gap-2 border-b px-2 sm:px-4">
        <button
          aria-label={t('app.menu')}
          aria-expanded={menu}
          className="grid size-9 place-items-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring md:hidden"
          onClick={() => setMenu(!menu)}
        >
          <Icon name={menu ? 'close' : 'menu'} className="text-[1.375rem]!" />
        </button>
        <button
          aria-label={t(folded ? 'app.unfold' : 'app.fold')}
          title={t(folded ? 'app.unfold' : 'app.fold')}
          aria-expanded={!folded}
          className="hidden size-8 place-items-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring md:grid"
          onClick={() => setFolded(!folded)}
        >
          <Icon name={folded ? 'left_panel_open' : 'left_panel_close'} className="text-[1.25rem]!" />
        </button>
        <Logo className="size-7" />
        <h1 className="text-[1.0625rem]">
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
          {onLogout && (
            <button
              aria-label={t('app.logout')}
              title={t('app.logout')}
              className="grid size-9 place-items-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring md:size-7"
              onClick={onLogout}
            >
              <Icon name="logout" className="text-[1.125rem]!" />
            </button>
          )}
        </div>
      </header>
      <div className="relative flex min-h-0 flex-1">
        {menu && (
          <button
            aria-label={t('app.menu.close')}
            className="absolute inset-0 z-30 bg-black/60 md:hidden"
            onClick={() => setMenu(false)}
          />
        )}
        <Sidebar
          open={menu}
          folded={folded}
          projects={projects}
          sessions={sessions}
          selected={listing ? undefined : selected}
          jobs={jobs.length}
          listing={listing}
          onJobs={() => {
            setListing(true)
            setWatching(false)
            setMenu(false)
          }}
          onSelect={select}
          onOpen={(project) => {
            setMenu(false)
            void open(project)
          }}
          onClose={(id) => void close(id)}
          onCreate={(name) => void shelve(() => api.createProject(name))}
          onRename={(name, next) => shelve(() => api.renameProject(name, next))}
          onDelete={(name) => void shelve(() => api.deleteProject(name))}
          onRenameSession={(id, title) => void shelve(() => api.change(id, { title }))}
        />
        {listing ? (
          <Jobs
            jobs={jobs}
            sessions={sessions}
            onSelect={select}
            options={options}
            onChange={(job, change) => void shelve(() => api.changeJob(job.id, change))}
            onDelete={(job) => void shelve(() => api.deleteJob(job.id))}
          />
        ) : session ? (
          <div className={cn('min-w-0 flex-1', watching ? 'hidden lg:flex' : 'flex')}>
            <Chat
              key={session.id}
              session={session}
              options={options}
              onChange={change}
              onTurn={refresh}
              // Only a session that drives the browser of the server has it to show.
              onWatch={options?.watchable && session.browser === options.browser && !watching ? watch : undefined}
            />
          </div>
        ) : (
          <main className="grid min-w-0 flex-1 place-items-center p-6">
            <div className="max-w-sm text-center">
              <p className="text-[clamp(2rem,9vw,3.25rem)]">
                <Wordmark />
              </p>
              <p className="mt-4 text-base text-foreground">{t('app.tagline')}</p>
              <p className="mt-1 text-muted-foreground">
                {t('app.empty')}
              </p>
              <button
                className="mt-5 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background md:hidden"
                onClick={() => setMenu(true)}
              >
                {t('app.pick')}
              </button>
            </div>
          </main>
        )}
        {watching && session && !listing && (
          <div className="flex min-w-0 flex-1 lg:border-l">
            <BrowserView onClose={() => setWatching(false)} />
          </div>
        )}
      </div>
    </div>
  )
}
