import { useEffect, useMemo, useRef, useState } from 'react'
import { Composer } from '@/components/Composer'
import { Icon } from '@/components/Icon'
import { Spinner } from '@/components/Spinner'
import { TranscriptItem } from '@/components/TranscriptItem'
import type { Command, SessionInfo } from '@/contracts.gen'
import { useSession } from '@/hooks/useSession'
import { api } from '@/lib/api'
import { effortName } from '@/lib/options'
import { transcript } from '@/lib/transcript'

interface Props {
  session: SessionInfo
  model?: string
  onTurn: () => void
}

const NEAR_PX = 80

/** One session: its transcript and the box to answer it. Key it by the session id. */
export function Chat({ session, model, onTurn }: Props) {
  const { frames, connected } = useSession(session.id)
  const { items, busy } = useMemo(() => transcript(frames), [frames])
  const [answered, setAnswered] = useState<string[]>([])
  const [error, setError] = useState<string>()
  const scroller = useRef<HTMLDivElement>(null)
  const following = useRef(true)

  // Follow the newest event, unless the reader scrolled up to read.
  useEffect(() => {
    const box = scroller.current
    if (box && following.current) box.scrollTop = box.scrollHeight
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
    <section aria-label={`Session in ${session.project}`} className="flex min-w-0 flex-1 flex-col">
      <header className="flex h-11 shrink-0 items-center gap-2 border-b px-4">
        <Icon name="folder" className="text-[1.125rem]! text-muted-foreground" />
        <h2 className="truncate font-medium">{session.project}</h2>
        <span className="ml-auto flex shrink-0 items-center gap-3 text-xs text-muted-foreground">
          {!connected && (
            <span className="flex items-center gap-1.5 text-warning">
              <Spinner className="size-3 text-warning" />
              Reconnecting
            </span>
          )}
          {model && <span>{model}</span>}
          {session.effort && <span>{effortName(session.effort)} effort</span>}
        </span>
      </header>

      <div
        ref={scroller}
        className="min-h-0 flex-1 overflow-y-auto"
        onScroll={({ currentTarget: box }) => {
          following.current = box.scrollHeight - box.scrollTop - box.clientHeight < NEAR_PX
        }}
      >
        <div className="mx-auto flex min-h-full max-w-3xl flex-col gap-4 px-4 py-6">
          {items.length === 0 && (
            <div className="m-auto text-center text-muted-foreground">
              <p className="text-sm text-foreground">Nothing said yet.</p>
              <p>Describe the job. It works in {session.project} and asks before it acts.</p>
            </div>
          )}
          {items.map((item) => (
            <TranscriptItem
              key={item.seq}
              item={item}
              answered={item.kind === 'permission' && answered.includes(item.request.request_id)}
              onAnswer={answer}
            />
          ))}
          {busy && (
            <p className="flex items-center gap-2 text-xs text-muted-foreground">
              <Spinner className="size-3.5" />
              Working
            </p>
          )}
        </div>
      </div>

      <div className="mx-auto w-full max-w-3xl px-4 pb-4">
        {error && (
          <p role="alert" className="mb-2 flex items-center gap-2 text-xs text-destructive">
            <Icon name="error" className="text-[1rem]!" />
            {error}
          </p>
        )}
        <Composer
          busy={busy}
          onPrompt={(text) => void send({ type: 'prompt', text })}
          onStop={() => void send({ type: 'cancel' })}
        />
      </div>
    </section>
  )
}
