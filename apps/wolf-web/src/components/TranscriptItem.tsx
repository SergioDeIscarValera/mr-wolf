import { Icon } from '@/components/Icon'
import { Markdown } from '@/components/Markdown'
import { Button } from '@/components/ui/button'
import type { Item } from '@/lib/transcript'
import { cn } from '@/lib/utils'

const ENDS = {
  refused: { icon: 'block', tone: 'text-warning', label: 'Refused' },
  failed: { icon: 'error', tone: 'text-destructive', label: 'Failed' },
  cancelled: { icon: 'stop_circle', tone: 'text-muted-foreground', label: 'Stopped' },
  completed: { icon: 'check_circle', tone: 'text-muted-foreground', label: 'Done' },
}

/** The one line that says what a tool was asked: a command, a path, or the first value. */
function summary(input: Record<string, unknown>) {
  const value = input.command ?? input.file_path ?? input.pattern ?? Object.values(input)[0]
  return typeof value === 'string' ? value : JSON.stringify(value ?? '')
}

const block = 'overflow-x-auto rounded-md bg-muted p-3 font-mono text-xs whitespace-pre-wrap'

interface Props {
  item: Item
  answered: boolean
  onAnswer: (requestId: string, allow: boolean) => void
}

export function TranscriptItem({ item, answered, onAnswer }: Props) {
  switch (item.kind) {
    case 'prompt':
      return (
        <p className="ml-auto max-w-[80%] rounded-xl bg-secondary px-3.5 py-2 whitespace-pre-wrap">
          {item.text}
        </p>
      )
    case 'text':
      return <Markdown>{item.text}</Markdown>
    case 'tool':
      return (
        <details className="rounded-lg border bg-card text-card-foreground">
          <summary className="flex cursor-pointer items-center gap-2 px-3 py-2">
            <Icon name="terminal" className="text-muted-foreground" />
            <span className="font-medium">{item.call.tool}</span>
            <code className="truncate font-mono text-xs text-muted-foreground">
              {summary(item.call.input)}
            </code>
            {item.result?.is_error && <Icon name="error" className="ml-auto text-destructive" />}
            {!item.result && <Icon name="progress_activity" className="ml-auto animate-spin" />}
          </summary>
          <div className="space-y-2 border-t p-3">
            <pre className={block}>{JSON.stringify(item.call.input, null, 2)}</pre>
            {item.result && (
              <pre className={cn(block, item.result.is_error && 'text-destructive')}>
                {item.result.output}
              </pre>
            )}
          </div>
        </details>
      )
    case 'permission': {
      const waiting = item.open && !answered
      return (
        <div className={cn('space-y-3 rounded-lg border p-3', waiting && 'border-warning/60')}>
          <p className="flex items-center gap-2">
            <Icon name="shield" className={waiting ? 'text-warning' : 'text-muted-foreground'} />
            Wants to use <span className="font-medium">{item.request.tool}</span>
          </p>
          <pre className={block}>{summary(item.request.input)}</pre>
          {waiting && (
            <div className="flex gap-2">
              <Button size="sm" onClick={() => onAnswer(item.request.request_id, true)}>
                Allow
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={() => onAnswer(item.request.request_id, false)}
              >
                Deny
              </Button>
            </div>
          )}
        </div>
      )
    }
    case 'end': {
      const end = ENDS[item.outcome]
      return (
        <p className={cn('flex items-center gap-2 text-xs', end.tone)}>
          <Icon name={end.icon} />
          {end.label}
          {item.detail && <span className="text-muted-foreground">{item.detail}</span>}
        </p>
      )
    }
  }
}
