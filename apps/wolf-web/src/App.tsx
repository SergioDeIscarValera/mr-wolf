import { useCallback, useState } from 'react'
import { Chat } from '@/components/Chat'
import { Icon } from '@/components/Icon'
import { Logo, Wordmark } from '@/components/Logo'
import { Sidebar } from '@/components/Sidebar'
import { UsageBar } from '@/components/UsageBar'
import type { SessionChange } from '@/contracts.gen'
import { useChoice } from '@/hooks/useChoice'
import { useWorkspace } from '@/hooks/useWorkspace'
import { api } from '@/lib/api'

export default function App({ onLogout }: { onLogout?: () => void }) {
  const { projects, sessions, usage, options, error, refresh } = useWorkspace()
  const [selected, setSelected] = useState<string>()
  const [failure, setFailure] = useState<string>()
  // On a narrow screen the sessions and projects are a drawer: whether it is out.
  const [menu, setMenu] = useState(false)
  const session = sessions.find(({ id }) => id === selected)
  // What the last session was set to is what the next one starts on.
  const { model, effort, choose } = useChoice(options)

  const run = (action: () => Promise<void>) =>
    action().then(
      () => setFailure(undefined),
      (thrown: Error) => setFailure(thrown.message),
    )
  const open = (project: string) =>
    run(async () => {
      const opened = await api.open({ project, model: model?.id, effort })
      await refresh()
      setSelected(opened.id)
    })
  const close = (id: string) =>
    run(async () => {
      await api.close(id)
      await refresh()
    })
  const change = useCallback(
    (id: string, next: SessionChange) => {
      choose({ model: next.model ?? undefined, effort: next.effort ?? undefined })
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
    <div className="flex h-dvh flex-col">
      <header className="flex h-12 shrink-0 items-center gap-2 border-b px-2 sm:px-4">
        <button
          aria-label="Sessions and projects"
          aria-expanded={menu}
          className="grid size-9 place-items-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring md:hidden"
          onClick={() => setMenu(!menu)}
        >
          <Icon name={menu ? 'close' : 'menu'} className="text-[1.375rem]!" />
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
              aria-label="Log out"
              title="Log out"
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
            aria-label="Close the menu"
            className="absolute inset-0 z-30 bg-black/60 md:hidden"
            onClick={() => setMenu(false)}
          />
        )}
        <Sidebar
          open={menu}
          projects={projects}
          sessions={sessions}
          options={options}
          selected={selected}
          onSelect={(id) => {
            setSelected(id)
            setMenu(false)
          }}
          onOpen={(project) => {
            setMenu(false)
            void open(project)
          }}
          onClose={(id) => void close(id)}
          onCreate={(name) => void shelve(() => api.createProject(name))}
          onRename={(name, next) => void shelve(() => api.renameProject(name, next))}
          onDelete={(name) => void shelve(() => api.deleteProject(name))}
        />
        {session ? (
          <Chat
            key={session.id}
            session={session}
            options={options}
            onChange={change}
            onTurn={refresh}
          />
        ) : (
          <main className="grid min-w-0 flex-1 place-items-center p-6">
            <div className="max-w-sm text-center">
              <p className="text-[clamp(2rem,9vw,3.25rem)]">
                <Wordmark />
              </p>
              <p className="mt-4 text-base text-foreground">I solve problems.</p>
              <p className="mt-1 text-muted-foreground">
                Pick the project with the problem, and tell me what it is.
              </p>
              <button
                className="mt-5 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background md:hidden"
                onClick={() => setMenu(true)}
              >
                Pick a project
              </button>
            </div>
          </main>
        )}
      </div>
    </div>
  )
}
