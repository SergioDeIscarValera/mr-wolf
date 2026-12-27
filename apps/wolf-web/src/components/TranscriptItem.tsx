import { memo, useEffect, useRef, useState, type ReactNode } from 'react'
import { Icon } from '@/components/Icon'
import { Listen } from '@/components/Listen'
import { Markdown } from '@/components/Markdown'
import { MediaList } from '@/components/MediaList'
import { OwnPrompt } from '@/components/OwnPrompt'
import { QuestionCard } from '@/components/QuestionCard'
import { Spinner } from '@/components/Spinner'
import { Button } from '@/components/ui/button'
import { useWhole } from '@/hooks/useWhole'
import { copy } from '@/lib/clipboard'
import { preloadTerminal } from '@/lib/terminal'
import type { RewindRequest, VersionRequest } from '@/contracts.gen'
import { toolName, toolServer } from '@/lib/tools'
import type { Item, Said, Work } from '@/lib/transcript'
import { cn } from '@/lib/utils'
import { t } from '@/lib/i18n'

const ENDS = {
  refused: { icon: 'block', tone: 'text-warning' },
  failed: { icon: 'error', tone: 'text-destructive' },
  cancelled: { icon: 'stop_circle', tone: 'text-muted-foreground' },
  completed: { icon: 'check_circle', tone: 'text-muted-foreground' },
} as const

/** The one line that says what a tool was asked: a command, a path, or the first value. */
function summary(input: Record<string, unknown>) {
  const value = input.command ?? input.file_path ?? input.pattern ?? Object.values(input)[0]
  return typeof value === 'string' ? value : JSON.stringify(value ?? '')
}

/** Who says a prompt that is not of the person: the service, a job or another session. */
function origin({ sender, job, restart }: Said): Pick<FoldProps, 'icon' | 'title'> {
  if (restart) return { icon: 'restart_alt', title: t('restart.cut') }
  if (job) return { icon: 'schedule', title: t('job.from', { name: sender }) }
  return { icon: 'forum', title: t('peer.from', { sender }) }
}

const block =
  'max-h-80 overflow-auto rounded-md bg-background p-3 font-mono text-xs leading-relaxed whitespace-pre-wrap'

interface Props {
  /** The session the item belongs to: its media are fetched from it. */
  session: string
  item: Item
  answered: boolean
  onAnswer: (requestId: string, allow: boolean) => void
  onReply: (requestId: string, answers: Record<string, string>) => void
  /** Set when the session has a terminal: opens it with a command written at its prompt. */
  onTerminal?: (command: string) => void
  /** Whether the words of the agent offer to be said aloud. */
  offered?: boolean
  /** Said during the work, it waits for the agent to take it in. */
  queued?: boolean
  /** For a prompt of the person: the prompts that start each version of the conversation there. */
  versions?: string[]
  onRewind?: (request: RewindRequest) => void
  onVersion?: (request: VersionRequest) => void
}

/** Drawn again only when its own item changes: a transcript grows one item at a time. */
export const TranscriptItem = memo(function TranscriptItem({
  session,
  item,
  answered,
  onAnswer,
  onReply,
  onTerminal,
  offered,
  queued,
  versions,
  onRewind,
  onVersion,
}: Props) {
  switch (item.kind) {
    case 'prompt':
      if (item.sender || item.restart)
        // Not the person says it: it reads as the work of the agent does.
        return (
          <Fold
            {...origin(item)}
            line={item.text}
          >
            <pre className={block}>{item.text}</pre>
          </Fold>
        )
      return (
        <OwnPrompt
          session={session}
          item={item}
          queued={queued}
          versions={versions}
          onRewind={onRewind}
          onVersion={onVersion}
        />
      )
    case 'media':
      return (
        <div className="space-y-2">
          {item.note && <p className="text-sm leading-relaxed">{item.note}</p>}
          <MediaList session={session} media={item.media} from={t('media.shared')} />
        </div>
      )
    case 'command':
      return <Command item={item} onTerminal={onTerminal} />
    case 'text':
      return <Words item={item} offered={offered} />
    case 'tool':
      return (
        <div className="space-y-2">
          <Tool session={session} item={item} />
          {/* Out of the fold: a picture is worth seeing without opening anything. */}
          <MediaList session={session} media={item.result?.media ?? []} from={toolName(item.call.tool)} />
        </div>
      )
    case 'permission': {
      const waiting = item.open && !answered
      return (
        <div
          className={cn(
            'space-y-3 rounded-lg border bg-card p-3',
            waiting && 'border-warning/50 bg-warning/5',
          )}
        >
          <p className="flex items-center gap-2">
            <Icon
              name={waiting ? 'shield_question' : 'shield'}
              className={cn('text-[1.125rem]!', waiting ? 'text-warning' : 'text-muted-foreground')}
            />
            <span>
              {t(waiting ? 'permission.wants' : 'permission.asked')}{' '}
              <span className="font-medium" title={item.request.tool}>
                {toolName(item.request.tool)}
              </span>
              {/* Whoever allows it must know whose it is, on a phone too. */}
              <Served tool={item.request.tool} className="ml-1.5" />
            </span>
          </p>
          <pre className={block}>{summary(item.request.input)}</pre>
          {waiting && (
            <div className="flex gap-2">
              <Button size="sm" onClick={() => onAnswer(item.request.request_id, true)}>
                {t('permission.allow')}
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={() => onAnswer(item.request.request_id, false)}
              >
                {t('permission.deny')}
              </Button>
            </div>
          )}
        </div>
      )
    }
    case 'question':
      return <QuestionCard item={item} onReply={onReply} />
    case 'end': {
      const end = ENDS[item.outcome]
      return (
        <p className={cn('flex items-start gap-2 text-xs', end.tone)}>
          <Icon name={end.icon} className="text-[1rem]!" />
          <span>
            {t(`end.${item.outcome}`)}
            {item.detail && <span className="text-muted-foreground">. {item.detail}</span>}
          </span>
        </p>
      )
    }
  }
})

function Words({ item, offered }: { item: Extract<Item, { kind: 'text' }>; offered?: boolean }) {
  const words = useRef<HTMLDivElement>(null)
  return (
    <div className="text-sm">
      <div ref={words}>
        <Markdown of={item} />
      </div>
      <Listen to={words} offered={offered} />
    </div>
  )
}

/** A command only the person can run: their terminal, with it written at the prompt, or a copy. */
function Command({ item, onTerminal }: { item: Extract<Item, { kind: 'command' }>; onTerminal?: (command: string) => void }) {
  const [copied, setCopied] = useState(false)
  // Its button is what a person presses next: the terminal is fetched while they read.
  const terminal = Boolean(onTerminal)
  useEffect(() => {
    if (terminal) void preloadTerminal().catch(() => {})
  }, [terminal])
  return (
    <div className="space-y-2.5 rounded-lg border border-primary/40 bg-primary/5 p-3">
      <p className="flex items-center gap-2">
        <Icon name="terminal" className="text-[1.125rem]! text-primary" />
        <span className="font-medium">{t('command.title')}</span>
      </p>
      {item.note && <p className="text-sm leading-relaxed">{item.note}</p>}
      <pre className={cn(block, 'wrap-anywhere')}>
        <span className="text-muted-foreground select-none">$ </span>
        {item.command}
      </pre>
      <div className="flex flex-wrap items-center gap-2">
        {onTerminal && (
          <Button size="sm" onClick={() => onTerminal(item.command)}>
            <Icon name="terminal" className="text-[1rem]!" />
            {t('command.run')}
          </Button>
        )}
        <Button
          size="sm"
          variant="outline"
          onClick={() => void copy(item.command).then(setCopied)}
        >
          <Icon name={copied ? 'check' : 'content_copy'} className="text-[1rem]!" />
          {t(copied ? 'command.copied' : 'command.copy')}
        </Button>
        {onTerminal && <span className="text-xs text-muted-foreground">{t('command.hint')}</span>}
      </div>
    </div>
  )
}

/** Who serves a tool that is not of the CLI, after its name. */
function Served({ tool, className }: { tool: string; className?: string }) {
  const server = toolServer(tool)
  if (!server) return null
  return (
    <span className={cn('shrink-0 text-xs text-muted-foreground', className)} title={tool}>
      {server}
    </span>
  )
}

/** The tool an agent messages another session with, as the engine names it. */
const MESSAGE = 'mcp__wolf__message_session'

const messaging = ({ tool, input }: Work['call']) => tool === MESSAGE && typeof input.message === 'string'

/** What a tool was asked and what it answered, in full. */
function Whole({ session, item }: { session: string; item: Work }) {
  const { work, missing } = useWhole(session, item)
  const { call, result } = work
  return (
    <>
      <pre className={block}>
        {messaging(call) ? (call.input.message as string) : JSON.stringify(call.input, null, 2)}
      </pre>
      {result && (
        <pre className={cn(block, result.is_error && 'text-destructive')}>{result.output || t('tool.none')}</pre>
      )}
      {missing && (
        <p role="status" className="flex items-center gap-1.5 px-1 text-xs text-muted-foreground">
          {missing === 'coming' ? <Spinner className="size-3" /> : <Icon name="error" className="text-[0.875rem]!" />}
          {t(`tool.rest.${missing}`)}
        </p>
      )}
    </>
  )
}

/** A tool call. Its input and output can be long, so they are drawn only once it is opened. */
function Tool({ session, item }: { session: string; item: Work }) {
  const { call, result } = item
  const message = messaging(call)
  return (
    <Fold
      icon={message ? 'forum' : undefined}
      title={message ? t('peer.to') : toolName(call.tool)}
      by={message ? undefined : <Served tool={call.tool} className="max-sm:hidden" />}
      line={message ? (call.input.message as string) : summary(call.input)}
      mark={
        !result ? (
          <Spinner className="size-3.5" />
        ) : result.is_error ? (
          <Icon name="error" className="text-[1.125rem]! text-destructive" />
        ) : (
          <Icon name="check" className="text-[1.125rem]! text-muted-foreground" />
        )
      }
    >
      <Whole session={session} item={item} />
    </Fold>
  )
}

interface FoldProps {
  icon?: 'forum' | 'schedule' | 'restart_alt'
  title: string
  /** Whose it is, after its name. */
  by?: ReactNode
  line: string
  mark?: ReactNode
  children: ReactNode
}

/** One line that opens. What it holds is drawn only once it is opened. */
function Fold({ icon, title, by, line, mark, children }: FoldProps) {
  const [open, setOpen] = useState(false)
  return (
    <details
      className="group rounded-lg border bg-card open:pb-0"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary className="flex cursor-pointer list-none items-center gap-2 rounded-lg px-3 py-2 outline-none focus-visible:ring-2 focus-visible:ring-ring [&::-webkit-details-marker]:hidden">
        <Icon
          name="chevron_right"
          className="text-[1.125rem]! text-muted-foreground transition-transform group-open:rotate-90"
        />
        {icon && <Icon name={icon} className="text-[1.125rem]! text-primary" />}
        <span className="min-w-0 truncate font-medium">{title}</span>
        {by}
        <code className="min-w-0 flex-1 truncate font-mono text-xs text-muted-foreground">
          {line}
        </code>
        {mark}
      </summary>
      {open && <div className="space-y-2 border-t p-2">{children}</div>}
    </details>
  )
}
