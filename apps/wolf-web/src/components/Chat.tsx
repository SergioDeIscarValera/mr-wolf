import { useEffect, useMemo, useRef, useState } from 'react'
import { Composer } from '@/components/Composer'
import { Icon } from '@/components/Icon'
import { TranscriptItem } from '@/components/TranscriptItem'
import { Badge } from '@/components/ui/badge'
import { ScrollArea } from '@/components/ui/scroll-area'
import type { Command, SessionInfo } from '@/contracts.gen'
import { useSession } from '@/hooks/useSession'
import { api } from '@/lib/api'
import { transcript } from '@/lib/transcript'

/** One session: its transcript and the box to answer it. Key it by the session id. */
export function Chat({ session, onTurn }: { session: SessionInfo; onTurn: () => void }) {
  const { frames, connected } = useSession(session.id)
  const { items, busy, model } = useMemo(() => transcript(frames), [frames])
  const [answered, setAnswered] = useState<string[]>([])
  const [error, setError] = useState<string>()
  const bottom = useRef<HTMLDivElement>(null)

  useEffect(() => {
    // Browsers return a promise here, and an effect may only return its clean-up.
    void bottom.current?.scrollIntoView({ block: 'end' })
  }, [frames.length])

  // The list of sessions shows who is busy: tell it when that changes here.
  useEffect(() => {
    onTurn()
  }, [busy, onTurn])

  const send = (command: Command) =>
    api.send(session.id, command).then(
      () => setError(undefined),
      (thrown: Error) => setError(thrown.message),
    )
  const answer = (requestId: string, allow: boolean) => {
    setAnswered((ids) => [...ids, requestId])
    void send({ type: 'permission.answer', request_id: requestId, allow })
  }

  return (
    <section className="flex min-h-0 flex-1 flex-col">
      <header className="flex items-center gap-2 border-b px-4 py-2.5">
        <Icon name="folder" className="text-muted-foreground" />
        <h2 className="font-medium">{session.project}</h2>
        {model && <Badge variant="outline">{model}</Badge>}
        {!connected && <Badge variant="destructive">Offline</Badge>}
      </header>
      <ScrollArea className="min-h-0 flex-1">
        <div className="mx-auto flex max-w-3xl flex-col gap-4 p-4">
          {items.map((item) => (
            <TranscriptItem
              key={item.seq}
              item={item}
              answered={item.kind === 'permission' && answered.includes(item.request.request_id)}
              onAnswer={answer}
            />
          ))}
          {busy && <Icon name="progress_activity" className="animate-spin self-start text-primary" />}
          <div ref={bottom} />
        </div>
      </ScrollArea>
      {error && <p className="px-4 pb-2 text-xs text-destructive">{error}</p>}
      <div className="mx-auto w-full max-w-3xl">
        <Composer
          busy={busy}
          onPrompt={(text) => void send({ type: 'prompt', text })}
          onStop={() => void send({ type: 'cancel' })}
        />
      </div>
    </section>
  )
}
