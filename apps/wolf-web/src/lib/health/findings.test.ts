import { expect, test } from 'vitest'
import type { MachineReading, SessionInfo } from '@/contracts.gen'
import { findings } from '@/lib/health/findings'

const GiB = 2 ** 30

function reading(change: Partial<MachineReading> = {}): MachineReading {
  return {
    at: 1,
    uptime: 1,
    cpu: { model: 'Ryzen', used: 0.1, cores: [0.1], load: [0, 0, 0] },
    memory: { total: 16 * GiB, available: 8 * GiB, cached: 0, swap_total: 0, swap_used: 0 },
    group: { memory: GiB, limit: 8 * GiB, release_at: 0.8, cpu: 0, oom_kills: 0 },
    pressure: { cpu: 0, memory: 0, io: 0 },
    gpus: [],
    disks: [{ path: '/', total: 100 * GiB, used: 10 * GiB, roles: ['projects'] }],
    traffic: { received: 0, sent: 0, read: 0, written: 0 },
    process_count: 1,
    processes: [],
    sessions: [],
    ...change,
  }
}

const idle: SessionInfo = { id: 's1', project: 'car', state: 'idle', title: 'Clean the car' }

test('a calm machine has nothing to say', () => {
  expect(findings(reading(), [idle])).toEqual([])
})

test('the worst comes first: the kernel ending processes before a disk filling up', () => {
  const found = findings(
    reading({
      group: { memory: 7 * GiB, limit: 8 * GiB, release_at: 0.8, cpu: 0, oom_kills: 2 },
      disks: [{ path: '/tmp', total: 100, used: 92, roles: ['temporary'] }],
    }),
    [],
  )
  expect(found.map(({ key }) => key)).toEqual(['health.finding.oom', 'health.finding.group.release', 'health.finding.disk'])
  expect(found.map(({ level }) => level)).toEqual(['critical', 'warning', 'warning'])
})

test('processes of a closed session, or of an idle one taking much, are worth ending', () => {
  const loads = [
    { session: 'gone', processes: 136, cpu: 0, memory: 375 * 2 ** 20, busiest: 'chrome_crashpad' },
    { session: 's1', processes: 3, cpu: 1.2, memory: GiB / 2, busiest: 'blender' },
  ]
  const found = findings(reading({ sessions: loads }), [idle])
  expect(found.map(({ key, session }) => [key, session])).toEqual([
    ['health.finding.left.closed', 'gone'],
    ['health.finding.left.idle', 's1'],
  ])
  // A session at work runs what it runs, in a turn or in the background.
  for (const working of [{ state: 'busy' }, { background: true }] as const)
    expect(findings(reading({ sessions: loads.slice(1) }), [{ ...idle, ...working }])).toEqual([])
})

test('a full swap and memory waited for are told', () => {
  const found = findings(
    reading({
      memory: { total: 16 * GiB, available: GiB, cached: 0, swap_total: 4 * GiB, swap_used: 4 * GiB },
      pressure: { cpu: 0, memory: 0.2, io: 0 },
    }),
    [],
  )
  expect(found.map(({ key }) => key)).toEqual(['health.finding.memory', 'health.finding.swap', 'health.finding.stalled.memory'])
})

test('a session of somebody else is not taken for a closed one', () => {
  const load = { session: 's9', processes: 136, cpu: 3, memory: GiB, busiest: 'blender', owner: 'm1' }
  expect(findings(reading({ sessions: [load] }), [])).toEqual([])
})
