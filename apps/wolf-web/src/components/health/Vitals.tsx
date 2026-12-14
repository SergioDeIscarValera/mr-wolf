import { Icon, type SymbolName } from '@/components/Icon'
import { Spark } from '@/components/health/Gauges'
import type { MachineReading } from '@/contracts.gen'
import { WINDOW } from '@/hooks/useMachine'
import { type Level, TONES, bytes, degrees, level, rate, share } from '@/lib/health/format'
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

const used = ({ memory }: MachineReading) => (memory.total ? (memory.total - memory.available) / memory.total : 0)
const gpuBusy = ({ gpus }: MachineReading) => Math.max(0, ...gpus.map(({ busy }) => busy ?? 0))
const hottest = ({ cpu, gpus }: MachineReading) => Math.max(cpu.temperature ?? 0, ...gpus.map(({ temperature }) => temperature ?? 0))

function vitals(now: MachineReading, history: MachineReading[]): Vital[] {
  const line = (measure: (reading: MachineReading) => number) => history.map(measure)
  const gpu = now.gpus[0]
  const vitals: Vital[] = [
    {
      icon: 'speed',
      label: t('health.cpu'),
      value: share(now.cpu.used),
      detail: t('health.cpu.load', { load: now.cpu.load[0].toFixed(2), cores: now.cpu.cores.length }),
      tone: level(now.cpu.used),
      line: line(({ cpu }) => cpu.used),
      top: 1,
    },
    {
      icon: 'memory',
      label: t('health.memory'),
      value: share(used(now)),
      detail: t('health.of', { used: bytes(now.memory.total - now.memory.available), total: bytes(now.memory.total) }),
      tone: level(used(now)),
      line: line(used),
      top: 1,
    },
  ]
  if (gpu)
    vitals.push({
      icon: 'developer_board',
      label: t('health.gpu'),
      value: gpu.busy === null || gpu.busy === undefined ? '—' : share(gpuBusy(now)),
      detail: gpu.memory_total ? t('health.of', { used: bytes(gpu.memory_used ?? 0), total: bytes(gpu.memory_total) }) : gpu.name,
      tone: level(gpuBusy(now)),
      line: line(gpuBusy),
      top: 1,
    })
  if (hottest(now) > 0)
    vitals.push({
      icon: 'thermostat',
      label: t('health.heat'),
      value: degrees(hottest(now)),
      detail: gpu?.power ? t('health.power', { watts: Math.round(gpu.power) }) : t('health.heat.detail'),
      tone: level(hottest(now), 80, 90),
      line: line(hottest),
      top: 100,
    })
  vitals.push(
    {
      icon: 'settings_ethernet',
      label: t('health.network'),
      value: rate(now.traffic.received),
      detail: t('health.network.sent', { rate: rate(now.traffic.sent) }),
      tone: 'calm',
      line: line(({ traffic }) => traffic.received + traffic.sent),
    },
    {
      icon: 'hard_drive',
      label: t('health.disk'),
      value: rate(now.traffic.read + now.traffic.written),
      detail: t('health.disk.detail', { read: rate(now.traffic.read), written: rate(now.traffic.written) }),
      tone: 'calm',
      line: line(({ traffic }) => traffic.read + traffic.written),
    },
  )
  return vitals
}

/** The machine at a glance: each measure now, over the line of its last minute. */
export function Vitals({ reading, history }: { reading: MachineReading; history: MachineReading[] }) {
  return (
    <ul className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
      {vitals(reading, history).map(({ icon, label, value, detail, tone, line, top }) => (
        <li key={label} className="min-w-0 rounded-xl border bg-card p-3">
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
