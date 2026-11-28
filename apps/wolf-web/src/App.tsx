import { useCallback, useState } from 'react'
import { Chat } from '@/components/Chat'
import { Icon } from '@/components/Icon'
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
      <header className="flex h-11 shrink-0 items-center gap-2.5 border-b px-4">
        <Icon name="pets" className="text-primary" />
        <h1 className="font-semibold tracking-tight">Mr. Wolf</h1>
        {problem && (
          <p role="alert" className="ml-4 flex min-w-0 items-center gap-1.5 text-xs text-destructive">
            <Icon name="error" className="text-[1rem]!" />
            <span className="truncate" title={problem}>
              {problem}
            </span>
          </p>
        )}
        <div className="ml-auto flex items-center gap-4">
          <UsageBar status={usage} />
          {onLogout && (
            <button
              aria-label="Log out"
              title="Log out"
              className="grid size-7 place-items-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
              onClick={onLogout}
            >
              <Icon name="logout" className="text-[1.125rem]!" />
            </button>
          )}
        </div>
      </header>
      <div className="flex min-h-0 flex-1">
        <Sidebar
          projects={projects}
          sessions={sessions}
          options={options}
          selected={selected}
          onSelect={setSelected}
          onOpen={(project) => void open(project)}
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
          <main className="grid flex-1 place-items-center p-6">
            <div className="max-w-xs text-center text-muted-foreground">
              <Icon name="forum" className="mb-3 text-[2rem]! text-muted-foreground/60" />
              <p className="text-sm text-foreground">No session open here.</p>
              <p>Pick the project to work in, on the left.</p>
            </div>
          </main>
        )}
      </div>
    </div>
  )
}
