import { useState } from 'react'
import { type Asking, Confirm } from '@/components/Confirm'
import { Icon } from '@/components/Icon'
import { Button } from '@/components/ui/button'
import { Thinking } from '@/components/Thinking'
import type { Job, JobChange, Options, SessionInfo } from '@/contracts.gen'
import { language, t } from '@/lib/i18n'
import { describe } from '@/lib/schedule'

interface Props {
  jobs: Job[]
  /** The open sessions: the last run of a job is a way into one only while it is still there. */
  sessions: SessionInfo[]
  onSelect: (session: string) => void
  /** What a run can be given, and what it gets when the job names nothing. */
  options?: Options
  onChange: (job: Job, change: JobChange) => void
  onDelete: (job: Job) => void
}

/** A moment the API gives in seconds, as the person's own clock and language say it. */
const moment = (at: number) =>
  new Intl.DateTimeFormat(language(), {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  }).format(at * 1000)

/** The scheduled jobs: read here, paused and deleted here, made and changed by telling the agent. */
export function Jobs({ jobs, sessions, options, onSelect, onChange, onDelete }: Props) {
  const [asking, setAsking] = useState<Asking>()
  return (
    <main className="min-w-0 flex-1 overflow-y-auto">
      <div className="mx-auto max-w-3xl space-y-4 p-4 sm:p-6">
        <header>
          <h2 className="text-lg font-medium">{t('jobs.title')}</h2>
          <p className="mt-1 text-sm text-muted-foreground">{t('jobs.how')}</p>
        </header>
        {jobs.length === 0 && <p className="text-sm text-muted-foreground">{t('jobs.none')}</p>}
        <ul className="space-y-3">
          {jobs.map((job) => {
            const last = sessions.find(({ id }) => id === job.last_session)
            return (
              <li key={job.id} className="space-y-2 rounded-lg border bg-card p-3">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <h3 className="font-medium">{job.name}</h3>
                  <span className="flex items-center gap-1 text-xs text-muted-foreground">
                    <Icon name="folder" className="text-[0.875rem]!" />
                    {job.project}
                  </span>
                  {/* In words. As it was written for whoever wants it, on the pointer. */}
                  <span className="flex items-center gap-1 text-xs text-muted-foreground" title={job.schedule}>
                    <Icon name="schedule" className="text-[0.875rem]!" />
                    {describe(job.schedule, moment)}
                  </span>
                </div>
                <p className="line-clamp-3 text-sm whitespace-pre-wrap text-muted-foreground">
                  {job.prompt}
                </p>
                {/* The same choice a session has: its next runs think this hard. */}
                <Thinking
                  of={job.id}
                  options={options}
                  model={job.model ?? options?.model}
                  effort={job.effort ?? options?.effort}
                  disabled={false}
                  onChange={(change) => onChange(job, change)}
                />
                <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs">
                  <span className={job.paused ? 'text-warning' : undefined}>
                    {job.paused
                      ? t('jobs.paused')
                      : job.next_at
                        ? t('jobs.next', { when: moment(job.next_at) })
                        : t('jobs.over')}
                  </span>
                  {job.last_at &&
                    (last ? (
                      <button
                        className="text-primary underline-offset-2 outline-none hover:underline focus-visible:underline"
                        onClick={() => onSelect(last.id)}
                      >
                        {t('jobs.last', { when: moment(job.last_at) })}
                      </button>
                    ) : (
                      <span className="text-muted-foreground">
                        {t('jobs.last', { when: moment(job.last_at) })}
                      </span>
                    ))}
                  <span className="ml-auto flex gap-2">
                    <Button size="sm" variant="outline" onClick={() => onChange(job, { paused: !job.paused })}>
                      <Icon name={job.paused ? 'play_arrow' : 'pause'} className="text-[1rem]!" />
                      {t(job.paused ? 'jobs.resume' : 'jobs.pause')}
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      aria-label={t('jobs.delete.of', { name: job.name })}
                      onClick={() =>
                        setAsking({
                          title: t('jobs.delete.title', { name: job.name }),
                          body: t('jobs.delete.body'),
                          action: t('jobs.delete.action'),
                          onConfirm: () => onDelete(job),
                        })
                      }
                    >
                      <Icon name="delete" className="text-[1rem]!" />
                      {t('jobs.delete')}
                    </Button>
                  </span>
                </div>
              </li>
            )
          })}
        </ul>
      </div>
      <Confirm asking={asking} onDone={() => setAsking(undefined)} />
    </main>
  )
}
