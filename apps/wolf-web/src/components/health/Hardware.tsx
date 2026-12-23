import { Meter, Section } from '@/components/health/Gauges'
import type { MachineReading } from '@/contracts.gen'
import { bytes, degrees, level, share } from '@/lib/health/format'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

/** Each core as a column filled to how busy it is. */
export function Cores({ cpu }: Pick<MachineReading, 'cpu'>) {
  return (
    <Section title={t('health.cores')} aside={t('health.cpu.load', { load: cpu.load[0].toFixed(2), cores: cpu.cores.length })}>
      <div className="flex h-24 items-end gap-1" role="list" aria-label={t('health.cores')}>
        {cpu.cores.map((used, index) => (
          <div key={index} role="listitem" aria-label={t('health.core', { index: index + 1, share: share(used) })} className="h-full flex-1 overflow-hidden rounded-sm bg-muted">
            <div
              className={cn('size-full rounded-sm transition-transform duration-500 ease-notched', level(used) === 'calm' ? 'bg-primary' : 'bg-warning')}
              style={{ transform: `translateY(${(1 - Math.max(used, 0.02)) * 100}%)` }}
            />
          </div>
        ))}
      </div>
      <p className="mt-2 truncate text-[0.7rem] text-muted-foreground" title={cpu.model}>
        {cpu.model}
      </p>
      <p className="text-[0.7rem] text-muted-foreground">
        {t('health.cores.load', { one: cpu.load[0].toFixed(2), five: cpu.load[1].toFixed(2), fifteen: cpu.load[2].toFixed(2) })}
      </p>
    </Section>
  )
}

/** Where the deployment keeps things, the swap, and each GPU. */
export function Storage({ disks, memory, gpus }: Pick<MachineReading, 'disks' | 'memory' | 'gpus'>) {
  const rows = [
    ...disks.map(({ path, used, total, roles }) => ({
      key: path,
      name: path,
      detail: roles.map((role) => t(`health.role.${role}`)).join(' · '),
      used,
      total,
    })),
    ...(memory.swap_total ? [{ key: 'swap', name: t('health.swap'), detail: '', used: memory.swap_used, total: memory.swap_total }] : []),
    ...gpus.flatMap((gpu) =>
      gpu.shared_total
        ? [{ key: `${gpu.name} shared`, name: t('health.gpu.shared', { name: gpu.name }), detail: gpu.temperature ? degrees(gpu.temperature) : '', used: gpu.shared_used ?? 0, total: gpu.shared_total }]
        : [],
    ),
  ]
  return (
    <Section title={t('health.storage')} className="lg:col-span-2">
      <ul className="space-y-3">
        {rows.map(({ key, name, detail, used, total }) => (
          <li key={key}>
            <p className="mb-1 flex items-baseline justify-between gap-2 text-xs">
              <span className="min-w-0 truncate">
                <span className="font-mono">{name}</span>
                {detail && <span className="ml-2 text-muted-foreground">{detail}</span>}
              </span>
              <span className="shrink-0 font-mono text-muted-foreground tabular-nums">{t('health.of', { used: bytes(used), total: bytes(total) })}</span>
            </p>
            <Meter value={total ? used / total : 0} tone={level(total ? used / total : 0, 0.8, 0.9)} label={name} />
          </li>
        ))}
      </ul>
    </Section>
  )
}
