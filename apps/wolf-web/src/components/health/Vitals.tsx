import { Icon, type SymbolName } from '@/components/Icon'
import { Spark } from '@/components/health/Gauges'
import type { MachineReading } from '@/contracts.gen'
import { WINDOW } from '@/hooks/useMachine'
import { type Level, TONES, bytes, degrees, level, rate, share } from '@/lib/health/format'
import type { Measures } from '@/lib/health/measures'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

interface Vital {
  icon: SymbolName
  label: string
  value: string
  detail: string
  tone: Level
  line: number[]
  /** The top of its line: a share tops at the whole, a rate at its own peak. */
  top?: number
}

function vitals(now: MachineReading, history: Measures[]): Vital[] {
  const line = (measure: keyof Measures) => history.map((measures) => measures[measure])
  const newest = history[history.length - 1]
  const gpu = now.gpus[0]
  const vitals: Vital[] = [
    {
      icon: 'speed',
      label: t('health.cpu'),
      value: share(newest.cpu),
      detail: t('health.cpu.load', { load: now.cpu.load[0].toFixed(2), cores: now.cpu.cores.length }),
      tone: level(newest.cpu),
      line: line('cpu'),
      top: 1,
    },
    {
      icon: 'memory',
      label: t('health.memory'),
      value: share(newest.memory),
      detail: t('health.of', { used: bytes(now.memory.total - now.memory.available), total: bytes(now.memory.total) }),
      tone: level(newest.memory),
      line: line('memory'),
      top: 1,
    },
  ]
  if (gpu)
    vitals.push({
      icon: 'developer_board',
      label: t('health.gpu'),
      value: gpu.busy === null || gpu.busy === undefined ? '—' : share(newest.gpu),
      detail: gpu.memory_total ? t('health.of', { used: bytes(gpu.memory_used ?? 0), total: bytes(gpu.memory_total) }) : gpu.name,
      tone: level(newest.gpu),
      line: line('gpu'),
      top: 1,
    })
  if (newest.heat > 0)
    vitals.push({
      icon: 'thermostat',
      label: t('health.heat'),
      value: degrees(newest.heat),
      detail: gpu?.power ? t('health.power', { watts: Math.round(gpu.power) }) : t('health.heat.detail'),
      tone: level(newest.heat, 80, 90),
      line: line('heat'),
      top: 100,
    })
  vitals.push(
    {
      icon: 'settings_ethernet',
      label: t('health.network'),
      value: rate(now.traffic.received),
      detail: t('health.network.sent', { rate: rate(now.traffic.sent) }),
      tone: 'calm',
      line: line('network'),
    },
    {
      icon: 'hard_drive',
      label: t('health.disk'),
      value: rate(newest.disk),
      detail: t('health.disk.detail', { read: rate(now.traffic.read), written: rate(now.traffic.written) }),
      tone: 'calm',
      line: line('disk'),
    },
  )
  return vitals
}

/** The machine at a glance: each measure now, over the line of its last minute. */
export function Vitals({ reading, history }: { reading: MachineReading; history: Measures[] }) {
  return (
    <ul className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
      {vitals(reading, history).map(({ icon, label, value, detail, tone, line, top }) => (
        <li key={label} className="min-w-0 rounded-xl border bg-card p-3 contain-content">
          <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <Icon name={icon} className="text-[0.95rem]!" />
            {label}
          </p>
          <p className={cn('mt-1 truncate font-mono text-xl font-semibold tabular-nums', TONES[tone].text)}>{value}</p>
          <p className="truncate text-[0.7rem] text-muted-foreground" title={detail}>
            {detail}
          </p>
          <Spark values={line} slots={WINDOW} top={top} colour={TONES[tone].stroke} />
        </li>
      ))}
    </ul>
  )
}
