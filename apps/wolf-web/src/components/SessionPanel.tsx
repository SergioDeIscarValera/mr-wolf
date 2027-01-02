import { useEffect } from 'react'
import { Icon } from '@/components/Icon'
import { TaskDetail, TaskList } from '@/components/Tasks'
import { t } from '@/lib/i18n'
import { preloadTerminal } from '@/lib/terminal'
import type { Transcript } from '@/lib/transcript'
import { cn } from '@/lib/utils'

const PANEL =
  'absolute inset-y-0 right-0 z-10 flex max-w-full flex-col border-l bg-background shadow-lg'
const BESIDE = 'lg:static lg:shrink-0 lg:shadow-none'

interface Props {
  session: string
  transcript: Pick<Transcript, 'items' | 'inner' | 'tasks' | 'gauges'>
  /** Set when this session holds the browser the server opens: the way to see it. */
  onWatch?: () => void
  /** Whether the agent is on the web, or just was. */
  web: boolean
  /** Set when the session has a terminal of the server: the way to open it. */
  onTerminal?: () => void
  /** The task looked at up close, if any. */
  opened?: string
  onOpen: (task?: string) => void
  /** The chat has no room beside it, however wide the page: the panel goes over it. */
  over?: boolean
  onClose: () => void
}

/** What a session has beside its chat. Each thing it gains is one more part here. */
export function SessionPanel({ session, transcript, onWatch, web, onTerminal, opened, onOpen, over, onClose }: Props) {
  const { items, inner, tasks, gauges } = transcript
  const panel = cn(PANEL, !over && BESIDE)
  const task = tasks.find(({ id }) => id === opened)
  // Open, the panel is a hand on its way to the terminal: it is fetched meanwhile.
  const terminal = Boolean(onTerminal)
  useEffect(() => {
    if (terminal) void preloadTerminal().catch(() => {})
  }, [terminal])
  if (task)
    return (
      // What a sub-agent does reads like a chat: it takes the room of one.
      <aside aria-label={task.description} className={cn(panel, 'w-full sm:w-md')}>
        <TaskDetail
          session={session}
          task={task}
          gauge={task.call ? gauges[task.call] : undefined}
          call={items.find((item) => item.kind === 'tool' && item.call.call_id === task.call)}
          said={(task.call && inner[task.call]) || []}
          onBack={() => onOpen()}
          onClose={onClose}
        />
      </aside>
    )
  return (
    <aside aria-label={t('panel.label')} className={cn(panel, 'w-96 overflow-y-auto')}>
      <header className="sticky top-0 flex h-11 shrink-0 items-center border-b bg-background pr-2 pl-4">
        <h2 className="font-medium">{t('panel.label')}</h2>
        <button
          aria-label={t('panel.close')}
          className="ml-auto grid size-8 place-items-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
          onClick={onClose}
        >
          <Icon name="close" className="text-[1.125rem]!" />
        </button>
      </header>
      <section className="flex flex-col gap-2 p-4">
        <h3 className="text-xs font-medium text-muted-foreground">{t('panel.browser')}</h3>
        {onWatch ? (
          <>
            <button
              className="flex items-center justify-center gap-2 rounded-md border px-3 py-2 outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
              onClick={onWatch}
            >
              <Icon name="language" className="text-[1.125rem]!" />
              {t('view.open')}
            </button>
            <p className="text-xs text-muted-foreground">{t(web ? 'panel.browser.on' : 'panel.browser.hint')}</p>
          </>
        ) : (
          <p className="text-xs text-muted-foreground">{t('panel.browser.none')}</p>
        )}
      </section>
      {onTerminal && (
        <section className="flex flex-col gap-2 border-t p-4">
          <h3 className="text-xs font-medium text-muted-foreground">{t('panel.terminal')}</h3>
          <button
            className="flex items-center justify-center gap-2 rounded-md border px-3 py-2 outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
            onClick={onTerminal}
          >
            <Icon name="terminal" className="text-[1.125rem]!" />
            {t('terminal.open.action')}
          </button>
          <p className="text-xs text-muted-foreground">{t('panel.terminal.hint')}</p>
        </section>
      )}
      <section className="flex flex-col gap-2 border-t p-4">
        <h3 className="text-xs font-medium text-muted-foreground">{t('tasks.label')}</h3>
        <TaskList tasks={tasks} gauges={gauges} onOpen={onOpen} />
      </section>
    </aside>
  )
}
