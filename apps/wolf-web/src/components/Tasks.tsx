import { type ComponentProps, memo } from 'react'
import { ContextLeft } from '@/components/ContextLeft'
import { Elapsed } from '@/components/Elapsed'
import { Icon } from '@/components/Icon'
import { Spinner } from '@/components/Spinner'
import { TranscriptItem } from '@/components/TranscriptItem'
import { usePaged } from '@/hooks/usePaged'
import { useWhole } from '@/hooks/useWhole'
import { language, t } from '@/lib/i18n'
import { modelLabel } from '@/lib/options'
import type { Gauge, Item, Task, Work } from '@/lib/transcript'
import { cn } from '@/lib/utils'

const ENDS = {
  completed: { icon: 'check_circle', tone: 'text-muted-foreground' },
  failed: { icon: 'error', tone: 'text-destructive' },
  stopped: { icon: 'block', tone: 'text-muted-foreground' },
} as const

const tokens = new Intl.NumberFormat(language(), { notation: 'compact', maximumFractionDigits: 1 })
const none = () => undefined
const HEAD_BUTTON =
  'grid size-8 shrink-0 place-items-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring'

/** Running first, in the order they began; then the finished, the latest first. */
const ordered = (tasks: Task[]) =>
  [...tasks].sort(
    (one, other) =>
      Number(Boolean(one.outcome)) - Number(Boolean(other.outcome)) ||
      (one.outcome ? (other.started ?? 0) - (one.started ?? 0) : (one.started ?? 0) - (other.started ?? 0)),
  )

/** What a task is, after its name: the model of a sub-agent and its kind, or a command. */
function kind(task: Task, gauge?: Gauge) {
  if (task.kind !== 'agent') return t(task.kind === 'command' ? 'tasks.command' : 'tasks.other')
  return [gauge && modelLabel(gauge.model), task.agent || t('tasks.agent')].filter(Boolean).join(' · ')
}

/** Where a task is: at work, or how it ended. */
function Mark({ task, className }: { task: Task; className?: string }) {
  const end = task.outcome && ENDS[task.outcome]
  if (!end) return <Spinner className={className} />
  return <Icon name={end.icon} className={cn('text-[1rem]!', end.tone, className)} />
}

const icon = (task: Task) => (task.kind === 'agent' ? 'smart_toy' : 'terminal')

function Further(button: ComponentProps<'button'>) {
  return (
    <button
      className="w-full rounded-md px-3 py-1 text-xs text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
      {...button}
    >
      {t('tasks.more')}
    </button>
  )
}

interface ListProps {
  tasks: Task[]
  gauges: Record<string, Gauge>
  onOpen: (id: string) => void
}

/** The work the agent set going beside its turn: one card each, that opens what it does. */
export const TaskList = memo(function TaskList({ tasks, gauges, onOpen }: ListProps) {
  const { drawn, more } = usePaged(ordered(tasks))
  if (tasks.length === 0) return <p className="text-xs text-muted-foreground">{t('tasks.none')}</p>
  return (
    <ul className="flex flex-col gap-2">
      {drawn.map((task) => {
        const gauge = task.call ? gauges[task.call] : undefined
        const latest = task.outcome ? task.summary : task.activity
        return (
          <li key={task.id}>
            <button
              className="flex w-full items-start gap-3 rounded-lg border px-3 py-2.5 text-left outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
              onClick={() => onOpen(task.id)}
            >
              <Mark task={task} className="mt-0.5" />
              <span className="flex min-w-0 flex-1 flex-col gap-1">
                <span className="flex items-baseline gap-2">
                  <span className="min-w-0 flex-1 truncate font-medium">{task.description}</span>
                  {task.started !== undefined && (
                    <span className="shrink-0 text-xs text-muted-foreground">
                      <Elapsed since={task.started} until={task.ended} />
                    </span>
                  )}
                </span>
                <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
                  <Icon name={icon(task)} className="text-[0.875rem]!" />
                  <span className="min-w-0 flex-1 truncate">{kind(task, gauge)}</span>
                  {gauge && <ContextLeft gauge={gauge} />}
                </span>
                {latest && <span className="truncate text-xs text-muted-foreground">{latest}</span>}
              </span>
            </button>
          </li>
        )
      })}
      {more && (
        <li>
          <Further {...more} />
        </li>
      )}
    </ul>
  )
})

interface CallProps {
  task: Task
  gauge?: Gauge
  onOpen: () => void
}

/** The call in the chat that set a task going: it follows the task, and opens it beside. */
export function TaskCall({ task, gauge, onOpen }: CallProps) {
  return (
    <button
      className="flex w-full items-center gap-2 rounded-lg border bg-card px-3 py-2 text-left outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
      onClick={onOpen}
    >
      <Icon name={icon(task)} className="text-[1.125rem]! text-muted-foreground" />
      <span className="min-w-0 truncate font-medium max-sm:flex-1">{task.description}</span>
      <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground max-sm:hidden">{kind(task, gauge)}</span>
      {task.started !== undefined && (
        <span className="shrink-0 text-xs text-muted-foreground">
          <Elapsed since={task.started} until={task.ended} />
        </span>
      )}
      <Mark task={task} />
    </button>
  )
}

/** What a task was asked, folded: the whole of it, which the chat may hold cut short. */
function Asked({ session, work: held }: { session: string; work: Work }) {
  const { input } = useWhole(session, held).work.call
  const asked = String(input.prompt ?? input.command ?? '')
  if (!asked) return null
  return (
    <details className="group rounded-lg border text-xs">
      <summary className="flex cursor-pointer list-none items-center gap-2 rounded-lg px-3 py-2 text-muted-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring [&::-webkit-details-marker]:hidden">
        <Icon name="chevron_right" className="text-[1.125rem]! transition-transform group-open:rotate-90" />
        {t('tasks.asked')}
      </summary>
      <p className="border-t px-3 py-2 whitespace-pre-wrap wrap-anywhere">{asked}</p>
    </details>
  )
}

const FACT = 'flex items-center gap-1.5 rounded-md bg-muted px-2 py-1 text-muted-foreground'

interface DetailProps {
  session: string
  task: Task
  gauge?: Gauge
  /** The call that set it going, as the agent made it. */
  call?: Item
  /** What a sub-agent said and did. */
  said: Item[]
  onBack: () => void
  onClose: () => void
}

/** One task up close: what it was asked, where it is, and, for a sub-agent, all it does. */
export function TaskDetail({ session, task, gauge, call, said, onBack, onClose }: DetailProps) {
  const { drawn, more } = usePaged(said)
  return (
    <>
      <header className="flex h-11 shrink-0 items-center gap-1 border-b px-2">
        <button aria-label={t('tasks.back')} className={HEAD_BUTTON} onClick={onBack}>
          <Icon name="arrow_back" className="text-[1.125rem]!" />
        </button>
        <h2 className="min-w-0 flex-1 truncate font-medium">{task.description}</h2>
        <button aria-label={t('panel.close')} className={HEAD_BUTTON} onClick={onClose}>
          <Icon name="close" className="text-[1.125rem]!" />
        </button>
      </header>
      <div className="flex shrink-0 flex-col gap-2.5 border-b px-4 py-3 text-xs">
        <p className="flex items-center gap-1.5 text-muted-foreground">
          <Icon name={icon(task)} className="text-[0.875rem]!" />
          <span className="min-w-0 truncate">{kind(task, gauge)}</span>
        </p>
        <ul className="flex flex-wrap gap-1.5">
          <li className={FACT}>
            <Mark task={task} className="size-3.5 text-[0.875rem]!" />
            {task.started !== undefined && <Elapsed since={task.started} until={task.ended} />}
          </li>
          {gauge && (
            <li className={cn(FACT, 'gap-1')}>
              <ContextLeft gauge={gauge} />
              {t('tasks.left')}
            </li>
          )}
          {task.kind === 'agent' && (
            <>
              <li className={FACT}>{t('tasks.tokens', { tokens: tokens.format(task.tokens) })}</li>
              <li className={FACT} title={t('tasks.tools', { tools: task.tools })}>
                <Icon name="build" className="text-[0.875rem]!" />
                <span className="sr-only">{t('tasks.tools', { tools: task.tools })}</span>
                <span aria-hidden>{task.tools}</span>
              </li>
            </>
          )}
        </ul>
      </div>
      <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto p-4">
        {call?.kind === 'tool' && <Asked session={session} work={call} />}
        {drawn.map((item) => (
          <TranscriptItem key={item.seq} session={session} item={item} answered={false} onAnswer={none} onReply={none} />
        ))}
        {more && <Further {...more} />}
        {task.kind !== 'agent' && task.summary && <p className="text-xs text-muted-foreground">{task.summary}</p>}
        {!task.outcome && task.activity && (
          <p className="flex items-center gap-2 text-xs text-muted-foreground">
            <Spinner className="size-3.5" />
            {task.activity}
          </p>
        )}
      </div>
    </>
  )
}
