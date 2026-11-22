import { useState } from 'react'
import { Chat } from '@/components/Chat'
import { Icon } from '@/components/Icon'
import { Sidebar } from '@/components/Sidebar'
import { UsageBar } from '@/components/UsageBar'
import { useWorkspace } from '@/hooks/useWorkspace'
import { api } from '@/lib/api'

export default function App() {
  const { projects, sessions, usage, error, refresh } = useWorkspace()
  const [selected, setSelected] = useState<string>()
  const session = sessions.find(({ id }) => id === selected)

  const open = async (project: string) => {
    const opened = await api.open({ project })
    await refresh()
    setSelected(opened.id)
  }
  const close = async (id: string) => {
    await api.close(id)
    await refresh()
  }

  return (
    <div className="flex h-dvh flex-col">
      <header className="flex items-center gap-3 border-b px-4 py-2.5">
        <Icon name="pets" className="text-primary" />
        <h1 className="font-medium">Mr. Wolf</h1>
        {error && <span className="text-xs text-destructive">{error}</span>}
        <div className="ml-auto">
          <UsageBar status={usage} />
        </div>
      </header>
      <div className="flex min-h-0 flex-1">
        <Sidebar
          projects={projects}
          sessions={sessions}
          selected={selected}
          onSelect={setSelected}
          onOpen={(project) => void open(project)}
          onClose={(id) => void close(id)}
        />
        {session ? (
          <Chat key={session.id} session={session} onTurn={refresh} />
        ) : (
          <main className="grid flex-1 place-items-center text-muted-foreground">
            Pick a project to start a session.
          </main>
        )}
      </div>
    </div>
  )
}
