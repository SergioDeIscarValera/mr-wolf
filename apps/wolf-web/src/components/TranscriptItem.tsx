import { memo, useState } from 'react'
import { Icon } from '@/components/Icon'
import { Markdown } from '@/components/Markdown'
import { MediaList } from '@/components/MediaList'
import { QuestionCard } from '@/components/QuestionCard'
import { Spinner } from '@/components/Spinner'
import { Button } from '@/components/ui/button'
import type { Item } from '@/lib/transcript'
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

const block =
  'max-h-80 overflow-auto rounded-md bg-background p-3 font-mono text-xs leading-relaxed whitespace-pre-wrap'

interface Props {
  /** The session the item belongs to: its media are fetched from it. */
  session: string
  item: Item
  answered: boolean
  onAnswer: (requestId: string, allow: boolean) => void
  onReply: (requestId: string, answers: Record<string, string>) => void
}

/** Drawn again only when its own item changes: a transcript grows one item at a time. */
export const TranscriptItem = memo(function TranscriptItem({
  session,
  item,
  answered,
  onAnswer,
  onReply,
}: Props) {
  switch (item.kind) {
    case 'prompt':
      if (item.sender)
        return (
          // Another session asks, not the person: it sits on the side of what is not theirs.
          <div className="max-w-[85%] rounded-2xl rounded-bl-md border border-primary/30 px-3.5 py-2">
            <p className="mb-1 flex items-center gap-1.5 text-xs text-muted-foreground">
              <Icon name="forum" className="text-[1rem]!" />
              {t('peer.from', { sender: item.sender })}
            </p>
            <p className="text-sm leading-relaxed whitespace-pre-wrap">{item.text}</p>
          </div>
        )
      return (
        <div className="ml-auto flex max-w-[85%] flex-col items-end gap-2">
          <MediaList session={session} media={item.media} from={t('media.attached')} />
          {item.text && (
            <p className="rounded-2xl rounded-br-md bg-secondary px-3.5 py-2 text-sm leading-relaxed whitespace-pre-wrap">
              {item.text}
            </p>
          )}
        </div>
      )
    case 'media':
      return (
        <div className="space-y-2">
          {item.note && <p className="text-sm leading-relaxed">{item.note}</p>}
          <MediaList session={session} media={item.media} from={t('media.shared')} />
        </div>
      )
    case 'text':
      return (
        <div className="text-sm">
          <Markdown>{item.text}</Markdown>
        </div>
      )
    case 'tool':
      return (
        <div className="space-y-2">
          <Tool item={item} />
          {/* Out of the fold: a picture is worth seeing without opening anything. */}
          <MediaList session={session} media={item.result?.media ?? []} from={item.call.tool} />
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
              <span className="font-medium">{item.request.tool}</span>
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

/** A tool call. Its input and output can be long, so they are drawn only once it is opened. */
function Tool({ item }: { item: Extract<Item, { kind: 'tool' }> }) {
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
            <span className="font-medium">{item.call.tool}</span>
            <code className="min-w-0 flex-1 truncate font-mono text-xs text-muted-foreground">
              {summary(item.call.input)}
            </code>
            {!item.result && <Spinner className="size-3.5" />}
            {item.result?.is_error && (
              <Icon name="error" className="text-[1.125rem]! text-destructive" />
            )}
            {item.result && !item.result.is_error && (
              <Icon name="check" className="text-[1.125rem]! text-muted-foreground" />
            )}
          </summary>
          {open && (
          <div className="space-y-2 border-t p-2">
            <pre className={block}>{JSON.stringify(item.call.input, null, 2)}</pre>
            {item.result && (
              <pre className={cn(block, item.result.is_error && 'text-destructive')}>
                {item.result.output || t('tool.none')}
              </pre>
            )}
          </div>
          )}
    </details>
  )
}
