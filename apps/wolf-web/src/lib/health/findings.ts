import type { MachineReading, SessionInfo, SessionLoad } from '@/contracts.gen'
import { bytes, degrees, share } from '@/lib/health/format'
import type { Key } from '@/lib/i18n'

export interface Finding {
  level: 'warning' | 'critical'
  key: Key
  values: Record<string, string | number>
  /** The session whose processes a person may end from it. */
  session?: string
}

// Past these, the deployment is about to lose a process to the kernel.
const GROUP_FULL = 0.95
const MEMORY_LOW = 0.1
const SWAP_FULL = 0.9
const DISK_FULL = 0.9
const DISK_GONE = 0.97
const HOT = 90
// The share of ten seconds processes waited for each resource before it is worth a word.
const STALLED = { memory: 0.1, io: 0.25, cpu: 0.5 } as const
// What an idle session's processes take before it looks like something left running.
const IDLE_CORES = 0.5
const IDLE_MEMORY = 2 ** 30
const IDLE_PROCESSES = 50

function group({ group }: MachineReading): Finding[] {
  if (!group) return []
  const found: Finding[] = []
  if (group.oom_kills > 0) found.push({ level: 'critical', key: 'health.finding.oom', values: { count: group.oom_kills } })
  if (!group.limit) return found
  const taken = group.memory / group.limit
  const values = { held: bytes(group.memory), limit: bytes(group.limit) }
  if (taken >= GROUP_FULL) found.push({ level: 'critical', key: 'health.finding.group.full', values })
  else if (taken >= group.release_at) found.push({ level: 'warning', key: 'health.finding.group.release', values })
  return found
}

function memory({ memory }: MachineReading): Finding[] {
  const found: Finding[] = []
  if (memory.total && memory.available / memory.total < MEMORY_LOW)
    found.push({ level: 'warning', key: 'health.finding.memory', values: { available: bytes(memory.available) } })
  if (memory.swap_total && memory.swap_used / memory.swap_total >= SWAP_FULL)
    found.push({ level: 'warning', key: 'health.finding.swap', values: { used: bytes(memory.swap_used), total: bytes(memory.swap_total) } })
  return found
}

function stalls({ pressure }: MachineReading): Finding[] {
  if (!pressure) return []
  return (['memory', 'io', 'cpu'] as const)
    .filter((resource) => pressure[resource] >= STALLED[resource])
    .map((resource): Finding => ({ level: 'warning', key: `health.finding.stalled.${resource}`, values: { share: share(pressure[resource]) } }))
}

function disks({ disks }: MachineReading): Finding[] {
  return disks
    .filter(({ used, total }) => total && used / total >= DISK_FULL)
    .map(({ path, used, total }): Finding => ({
      level: used / total >= DISK_GONE ? 'critical' : 'warning',
      key: 'health.finding.disk',
      values: { path, share: share(used / total), free: bytes(total - used) },
    }))
}

function heat({ cpu, gpus }: MachineReading): Finding[] {
  return [{ name: 'CPU', temperature: cpu.temperature }, ...gpus]
    .filter(({ temperature }) => (temperature ?? 0) >= HOT)
    .map(({ name, temperature }): Finding => ({ level: 'warning', key: 'health.finding.heat', values: { name, degrees: degrees(temperature ?? 0) } }))
}

const restless = ({ cpu, memory, processes }: SessionLoad) =>
  cpu >= IDLE_CORES || memory >= IDLE_MEMORY || processes >= IDLE_PROCESSES

function left(reading: MachineReading, open: SessionInfo[]): Finding[] {
  const known = new Map(open.map((session) => [session.id, session]))
  return reading.sessions.flatMap((load): Finding[] => {
    const session = known.get(load.session)
    const values = { title: session?.title ?? '', processes: load.processes, memory: bytes(load.memory), busiest: load.busiest }
    // Of somebody else, who may well be at work: not for whoever looks to end.
    if (!session && load.owner) return []
    if (!session) return [{ level: 'warning', key: 'health.finding.left.closed', values, session: load.session }]
    if (session.state === 'idle' && !session.background && restless(load)) return [{ level: 'warning', key: 'health.finding.left.idle', values, session: load.session }]
    return []
  })
}

/** What is wrong with the machine now, the worst first: each rule a threshold, none a guess. */
export function findings(reading: MachineReading, open: SessionInfo[]): Finding[] {
  const found = [group, memory, stalls, disks, heat].flatMap((rule) => rule(reading))
  return [...found, ...left(reading, open)].sort((one, other) => Number(other.level === 'critical') - Number(one.level === 'critical'))
}
