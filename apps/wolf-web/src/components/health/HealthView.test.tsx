import { act, cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { HealthView } from '@/components/health/HealthView'
import type { MachineReading, SessionInfo } from '@/contracts.gen'
import { Crew } from '@/hooks/usePeople'
import { api } from '@/lib/api'

type Socket = { onopen?: () => void; onmessage?: (message: { data: string }) => void; onclose?: () => void; close: () => void }
let socket: Socket
const GiB = 2 ** 30

const READING: MachineReading = {
  at: 10,
  uptime: 90000,
  cpu: { model: 'Ryzen 7', used: 0.42, cores: [0.9, 0.1], load: [1.5, 1, 0.5], temperature: 61 },
  memory: { total: 16 * GiB, available: 6 * GiB, cached: 2 * GiB, swap_total: 0, swap_used: 0 },
  group: { memory: 2 * GiB, limit: 8 * GiB, release_at: 0.8, cpu: 1.9, oom_kills: 0 },
  pressure: { cpu: 0, memory: 0, io: 0 },
  gpus: [{ name: 'AMD Barcelo', busy: 0.7, memory_used: GiB / 4, memory_total: GiB / 2 }],
  disks: [{ path: '/', total: 100 * GiB, used: 40 * GiB, roles: ['projects', 'data'] }],
  traffic: { received: 2048, sent: 1024, read: 0, written: 0 },
  process_count: 900,
  processes: [
    { pid: 4242, name: 'blender', command: 'blender -b car.blend -a', user: 'wolf', cpu: 3.8, memory: 2 * GiB, gpu: 0.7, session: 's1' },
    { pid: 77, name: 'uvicorn', command: 'uvicorn wolf_api', user: 'wolf', cpu: 0.1, memory: GiB / 4, wolf: true },
  ],
  sessions: [
    { session: 's1', processes: 4, cpu: 3.9, memory: 2 * GiB, gpu: 0.7, busiest: 'blender' },
    { session: 'gone', processes: 136, cpu: 0, memory: GiB / 3, busiest: 'chrome_crashpad' },
  ],
}
const SESSIONS: SessionInfo[] = [{ id: 's1', project: 'car', state: 'busy', title: 'Render the car' }]

beforeEach(() => {
  vi.spyOn(api, 'machine').mockImplementation(() => {
    socket = { close: vi.fn() }
    return socket as unknown as WebSocket
  })
  vi.spyOn(api, 'endProcesses').mockResolvedValue()
})

afterEach(cleanup)

test('a render counts for the session that started it, and a person opens it from there', async () => {
  const onSelect = vi.fn()
  render(<HealthView sessions={SESSIONS} onSelect={onSelect} />)
  act(() => socket.onmessage?.({ data: JSON.stringify(READING) }))
  const sessions = screen.getByRole('region', { name: 'Sessions' })
  expect(within(sessions).getByText('Render the car')).toBeTruthy()
  expect(within(sessions).getByText('390%')).toBeTruthy()
  const processes = screen.getByRole('region', { name: 'Processes' })
  await userEvent.click(within(processes).getByRole('button', { name: 'Render the car' }))
  expect(onSelect).toHaveBeenCalledWith('s1')
  expect(within(processes).getByText('Mr. Wolf')).toBeTruthy()
})

test('what a closed session left running is told, and ended once the person confirms', async () => {
  render(<HealthView sessions={SESSIONS} onSelect={() => {}} />)
  act(() => socket.onmessage?.({ data: JSON.stringify(READING) }))
  const finding = screen.getByText(/A closed session left 136 processes running/)
  await userEvent.click(within(finding.closest('li') as HTMLElement).getByRole('button', { name: 'End its processes' }))
  await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'End its processes' }))
  expect(api.endProcesses).toHaveBeenCalledWith('gone')
})

test('a session at work cannot have its processes ended from the board', () => {
  render(<HealthView sessions={SESSIONS} onSelect={() => {}} />)
  act(() => socket.onmessage?.({ data: JSON.stringify(READING) }))
  expect((screen.getByRole('button', { name: 'End the processes of Render the car' }) as HTMLButtonElement).disabled).toBe(true)
})

test('a session whose work goes on after its turn says so, and is not told as idle', () => {
  const after = { ...SESSIONS[0], state: 'idle' } as const
  const { rerender } = render(<HealthView sessions={[after]} onSelect={() => {}} />)
  act(() => socket.onmessage?.({ data: JSON.stringify(READING) }))
  expect(screen.getByText(/“Render the car” is idle/)).toBeTruthy()

  rerender(<HealthView sessions={[{ ...after, background: true }]} onSelect={() => {}} />)
  expect(screen.queryByText(/“Render the car” is idle/)).toBeNull()
  expect(screen.getByText(/Work in the background · 4 processes/)).toBeTruthy()
})

test('a session of somebody else is known by its owner, and is not mine to end', () => {
  const loads = [{ session: 's9', processes: 4, cpu: 1, memory: GiB, busiest: 'blender', owner: 'm1' }]
  render(
    <Crew value={{ me: { id: 'admin' }, people: [{ id: 'admin' }, { id: 'm1', name: 'Mia' }] }}>
      <HealthView sessions={SESSIONS} onSelect={() => {}} />
    </Crew>,
  )
  act(() => socket.onmessage?.({ data: JSON.stringify({ ...READING, sessions: loads }) }))
  const sessions = screen.getByRole('region', { name: 'Sessions' })
  expect(within(sessions).getByText('A session of Mia')).toBeTruthy()
  expect(within(sessions).queryByRole('button', { name: /^End/ })).toBeNull()
})

test('the list of processes keeps the room of those that left, until it is folded', async () => {
  render(<HealthView sessions={SESSIONS} onSelect={() => {}} />)
  const list = () => screen.getByRole('region', { name: 'Processes' })
  const tell = (count: number) => {
    const processes = Array.from({ length: count }, (_, pid) => ({ ...READING.processes[1], pid }))
    act(() => socket.onmessage?.({ data: JSON.stringify({ ...READING, processes }) }))
  }
  const room = () =>
    [...list().querySelectorAll<HTMLElement>('tbody tr')].reduce((sum, row) => sum + parseFloat(row.style.height), 0)
  tell(30)
  const ten = room()
  await userEvent.click(within(list()).getByRole('button', { name: /30/ }))
  expect(room()).toBeCloseTo(ten * 3)
  tell(24)
  expect(within(list()).getAllByRole('row')).toHaveLength(1 + 24)
  expect(room()).toBeCloseTo(ten * 3)
  await userEvent.click(within(list()).getByRole('button', { expanded: true }))
  expect(room()).toBeCloseTo(ten)
})
