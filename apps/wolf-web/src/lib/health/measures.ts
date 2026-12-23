import type { MachineReading } from '@/contracts.gen'

/** What the lines of the last minute draw of a reading, and all that is kept of it once another comes. */
export interface Measures {
  at: number
  cpu: number
  memory: number
  gpu: number
  heat: number
  network: number
  disk: number
}

export const measured = ({ at, cpu, memory, gpus, traffic }: MachineReading): Measures => ({
  at,
  cpu: cpu.used,
  memory: memory.total ? (memory.total - memory.available) / memory.total : 0,
  gpu: Math.max(0, ...gpus.map(({ busy }) => busy ?? 0)),
  heat: Math.max(cpu.temperature ?? 0, ...gpus.map(({ temperature }) => temperature ?? 0)),
  network: traffic.received + traffic.sent,
  disk: traffic.read + traffic.written,
})
