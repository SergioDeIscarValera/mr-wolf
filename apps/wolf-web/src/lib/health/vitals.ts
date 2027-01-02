import type { SymbolName } from '@/components/Icon'
import type { MachineReading } from '@/contracts.gen'
import { type Level, bytes, degrees, level, rate, share } from '@/lib/health/format'
import type { Measures } from '@/lib/health/measures'
import { t } from '@/lib/i18n'

export interface Vital {
  measure: keyof Measures
  icon: SymbolName
  label: string
  value: string
  detail: string
  tone: Level
  line: number[]
  /** The top of its line: a share tops at the whole, a rate at its own peak. */
  top?: number
}

/** Each measure of the machine now, in the words and the colour it is told with, and the line of its last minute. */
export function vitals(now: MachineReading, history: Measures[]): Vital[] {
  const line = (measure: keyof Measures) => history.map((measures) => measures[measure])
  const newest = history[history.length - 1]
  const gpu = now.gpus[0]
  const vitals: Vital[] = [
    {
      measure: 'cpu',
      icon: 'speed',
      label: t('health.cpu'),
      value: share(newest.cpu),
      detail: t('health.cpu.load', { load: now.cpu.load[0].toFixed(2), cores: now.cpu.cores.length }),
      tone: level(newest.cpu),
      line: line('cpu'),
      top: 1,
    },
    {
      measure: 'memory',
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
      measure: 'gpu',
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
      measure: 'heat',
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
      measure: 'network',
      icon: 'settings_ethernet',
      label: t('health.network'),
      value: rate(now.traffic.received),
      detail: t('health.network.sent', { rate: rate(now.traffic.sent) }),
      tone: 'calm',
      line: line('network'),
    },
    {
      measure: 'disk',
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
