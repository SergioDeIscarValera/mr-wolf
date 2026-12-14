import { Meter, Section } from '@/components/health/Gauges'
import type { GroupReading, Pressure } from '@/contracts.gen'
import { bytes, level, share } from '@/lib/health/format'
import { t } from '@/lib/i18n'

/** The memory the deployment may hold before the kernel ends one of its processes, and how much the machine holds its work back. */
export function Deployment({ group, pressure }: { group?: GroupReading | null; pressure?: Pressure | null }) {
  const taken = group?.limit ? group.memory / group.limit : 0
  return (
    <Section title={t('health.deployment')}>
      {group ? (
        <div className="space-y-2">
          <p className="flex items-baseline justify-between gap-2 text-xs text-muted-foreground">
            <span>{t('health.deployment.memory')}</span>
            <span className="font-mono text-sm text-foreground tabular-nums">
              {group.limit ? t('health.of', { used: bytes(group.memory), total: bytes(group.limit) }) : bytes(group.memory)}
            </span>
          </p>
          {group.limit && <Meter value={taken} tone={level(taken, group.release_at, 0.95)} mark={group.release_at} label={t('health.deployment.memory')} className="h-3" />}
          {group.limit && <p className="text-[0.7rem] text-muted-foreground">{t('health.deployment.release', { share: share(group.release_at) })}</p>}
          <dl className="grid grid-cols-2 gap-2 pt-1 text-xs">
            <div className="rounded-lg bg-background p-2">
              <dt className="text-muted-foreground">{t('health.deployment.cpu')}</dt>
              <dd className="font-mono text-base tabular-nums">{share(group.cpu)}</dd>
            </div>
            <div className="rounded-lg bg-background p-2">
              <dt className="text-muted-foreground">{t('health.deployment.oom')}</dt>
              <dd className={group.oom_kills ? 'font-mono text-base text-destructive tabular-nums' : 'font-mono text-base tabular-nums'}>{group.oom_kills}</dd>
            </div>
          </dl>
        </div>
      ) : (
        <p className="text-xs text-muted-foreground">{t('health.deployment.none')}</p>
      )}
      {pressure && (
        <div className="mt-4 space-y-1.5">
          <p className="text-xs text-muted-foreground">{t('health.pressure')}</p>
          {(['cpu', 'memory', 'io'] as const).map((resource) => (
            <div key={resource} className="flex items-center gap-2 text-xs">
              <span className="w-14 shrink-0 text-muted-foreground">{t(`health.pressure.${resource}`)}</span>
              <Meter value={pressure[resource]} tone={level(pressure[resource], 0.1, 0.25)} label={t(`health.pressure.${resource}`)} className="flex-1" />
              <span className="w-10 shrink-0 text-right font-mono tabular-nums">{share(pressure[resource])}</span>
            </div>
          ))}
        </div>
      )}
    </Section>
  )
}
