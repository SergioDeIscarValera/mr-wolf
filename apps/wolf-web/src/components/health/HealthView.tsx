import { useMemo, useState } from 'react'
import { type Asking, Confirm } from '@/components/Confirm'
import { Icon } from '@/components/Icon'
import { Spinner } from '@/components/Spinner'
import { Deployment } from '@/components/health/Deployment'
import { Findings } from '@/components/health/Findings'
import { Cores, Storage } from '@/components/health/Hardware'
import { Processes } from '@/components/health/Processes'
import { Sessions } from '@/components/health/Sessions'
import { Vitals } from '@/components/health/Vitals'
import type { SessionInfo } from '@/contracts.gen'
import { useMachine } from '@/hooks/useMachine'
import { api } from '@/lib/api'
import { findings } from '@/lib/health/findings'
import { bytes, uptime } from '@/lib/health/format'
import { t } from '@/lib/i18n'

interface Props {
  sessions: SessionInfo[]
  onSelect: (id: string) => void
}

/** The machine the deployment runs on, as it is this second, and what each session takes of it. */
export function HealthView({ sessions, onSelect }: Props) {
  const { reading, history, connected } = useMachine()
  const [asking, setAsking] = useState<Asking>()
  const [failure, setFailure] = useState<string>()
  const found = useMemo(() => (reading ? findings(reading, sessions) : []), [reading, sessions])
  const end = (id: string) => {
    const session = sessions.find((each) => each.id === id)
    const load = reading?.sessions.find(({ session }) => session === id)
    setAsking({
      title: t('health.end.title', { title: session ? (session.title ?? t('side.session.new')) : t('health.sessions.closed') }),
      body: t(session ? 'health.end.body' : 'health.end.body.closed', { processes: load?.processes ?? 0, memory: bytes(load?.memory ?? 0) }),
      action: t('health.end'),
      onConfirm: () => {
        setFailure(undefined)
        api.endProcesses(id).catch((thrown: Error) => setFailure(thrown.message))
      },
    })
  }
  return (
    <main className="min-w-0 flex-1 overflow-y-auto">
      <div className="mx-auto max-w-7xl space-y-4 p-4 sm:p-6">
        <header className="flex flex-wrap items-center gap-x-4 gap-y-1">
          <h2 className="title-card text-2xl">{t('health.title')}</h2>
          <p className="flex items-center gap-1.5 text-xs text-muted-foreground" role="status">
            <span aria-hidden className={connected ? 'size-2 animate-pulse rounded-full bg-primary' : 'size-2 rounded-full bg-muted-foreground'} />
            {connected ? t('health.live') : t('health.connecting')}
          </p>
          {reading && (
            <p className="ml-auto flex items-center gap-3 text-xs text-muted-foreground">
              <span className="flex items-center gap-1">
                <Icon name="schedule" className="text-[0.875rem]!" />
                {t('health.uptime', { uptime: uptime(reading.uptime) })}
              </span>
              <span>{t('health.processes.of', { count: reading.process_count })}</span>
            </p>
          )}
        </header>
        {failure && (
          <p role="alert" className="text-sm text-destructive">
            {failure}
          </p>
        )}
        {!reading ? (
          <Spinner className="mx-auto mt-16 size-6" />
        ) : (
          <>
            <Findings found={found} onEnd={end} />
            <Vitals reading={reading} history={history} />
            <div className="grid gap-4 lg:grid-cols-3">
              <Sessions loads={reading.sessions} sessions={sessions} cores={reading.cpu.cores.length} onSelect={onSelect} onEnd={end} />
              <Deployment group={reading.group} pressure={reading.pressure} />
              <Processes loads={reading.processes} count={reading.process_count} sessions={sessions} onSelect={onSelect} />
              <Cores cpu={reading.cpu} />
              <Storage disks={reading.disks} memory={reading.memory} gpus={reading.gpus} />
            </div>
          </>
        )}
      </div>
      <Confirm asking={asking} onDone={() => setAsking(undefined)} />
    </main>
  )
}
