import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { Sidebar } from '@/components/Sidebar'
import type { SessionInfo } from '@/contracts.gen'
import { Crew } from '@/hooks/usePeople'

afterEach(() => {
  cleanup()
  localStorage.clear()
})

const PROJECTS = [{ name: 'car' }, { name: 'garage' }, { name: 'house' }]
const session = (id: string, project: string, title: string | null, active_at: number): SessionInfo => ({
  id,
  project,
  state: 'idle',
  title,
  active_at,
})
// As the API lists them: the last one touched first.
const SESSIONS = [
  session('s3', 'house', 'Fix the tap', 30),
  session('s2', 'car', 'Clean the seats', 20),
  session('s1', 'car', null, 10),
]

const handlers = () => ({
  onSelect: vi.fn(),
  onOpen: vi.fn(),
  onClose: vi.fn(),
  onCreate: vi.fn(),
  onRename: vi.fn(async () => true),
  onDelete: vi.fn(),
  onBoard: vi.fn(),
  onReach: vi.fn(),
  onRenameSession: vi.fn(),
  onArchive: vi.fn(),
  onArchiveSession: vi.fn(),
  noticed: false,
  onNotices: vi.fn(),
})

function sidebar() {
  const on = handlers()
  render(<Sidebar open projects={PROJECTS} sessions={SESSIONS} selected="s2" jobs={2} {...on} />)
  return on
}

const listed = () =>
  screen
    .getAllByRole('button')
    .filter((row) => row.hasAttribute('aria-expanded') && !row.hasAttribute('aria-label'))
    .map((row) => row.textContent)

test('sessions sit under their project, and the projects go by name', () => {
  sidebar()
  expect(listed()).toEqual(['car', 'garage', 'house'])
  const car = screen.getByRole('button', { name: 'car' }).closest('li') as HTMLElement
  expect(within(car).getByText('Clean the seats')).toBeTruthy()
  expect(within(car).getAllByText('New session')).toHaveLength(2)
  // A project nobody works in is folded.
  expect(screen.getByRole('button', { name: 'garage' }).getAttribute('aria-expanded')).toBe('false')
})

test('the names are ordered as a person reads them, whatever their case or their numbers', () => {
  const projects = ['v10', 'Zeta', 'alpha', 'v2', 'Beta'].map((name) => ({ name }))
  render(<Sidebar open projects={projects} sessions={[]} jobs={0} {...handlers()} />)
  expect(listed()).toEqual(['alpha', 'Beta', 'v2', 'v10', 'Zeta'])
})

test('what was folded and unfolded is how the projects stand when the page is opened again', async () => {
  const user = userEvent.setup()
  sidebar()
  await user.click(screen.getByRole('button', { name: 'car' }))
  await user.click(screen.getByRole('button', { name: 'garage' }))
  cleanup()

  sidebar()
  // Folded, a project says after its name how many sessions it holds.
  const open = (name: string) =>
    screen.getByRole('button', { name: new RegExp(`^${name}`) }).getAttribute('aria-expanded')
  expect([open('car'), open('garage'), open('house')]).toEqual(['false', 'true', 'true'])
})

test('a pinned project goes first, stays there when the page is opened again, and goes back', async () => {
  const user = userEvent.setup()
  sidebar()
  await user.click(screen.getByRole('button', { name: 'Pin house' }))
  expect(listed()).toEqual(['house', 'car', 'garage'])
  cleanup()

  sidebar()
  expect(listed()).toEqual(['house', 'car', 'garage'])
  await user.click(screen.getByRole('button', { name: 'Unpin house', pressed: true }))
  expect(listed()).toEqual(['car', 'garage', 'house'])
})

async function orderBy(user: ReturnType<typeof userEvent.setup>, order: string) {
  await user.click(screen.getByRole('combobox', { name: 'Order of the projects' }))
  await user.click(await screen.findByRole('option', { name: order }))
}

test('the projects go by their last activity, by name or by hand, as chosen, and stay so', async () => {
  const user = userEvent.setup()
  sidebar()
  await orderBy(user, 'Last activity')
  expect(listed()).toEqual(['house', 'car', 'garage'])
  expect(screen.queryByRole('button', { name: 'Move car up' })).toBeNull()
  cleanup()

  sidebar()
  expect(listed()).toEqual(['house', 'car', 'garage'])
  await orderBy(user, 'Alphabetical')
  expect(listed()).toEqual(['car', 'garage', 'house'])
})

test('by hand a project moves up, down and onto another, and keeps its place renamed', async () => {
  const user = userEvent.setup()
  const on = handlers()
  const draw = (projects: typeof PROJECTS) => <Sidebar open projects={projects} sessions={SESSIONS} jobs={0} {...on} />
  const { rerender } = render(draw(PROJECTS))
  await orderBy(user, 'Last activity')
  await orderBy(user, 'Manual')
  // By hand it starts as it was shown.
  expect(listed()).toEqual(['house', 'car', 'garage'])
  expect(screen.queryByRole('button', { name: 'Move house up' })).toBeNull()
  await user.click(screen.getByRole('button', { name: 'Move garage up' }))
  expect(listed()).toEqual(['house', 'garage', 'car'])
  await user.click(screen.getByRole('button', { name: 'Move house down' }))
  expect(listed()).toEqual(['garage', 'house', 'car'])

  const carried = { types: ['application/x-wolf-project'], setData: vi.fn(), getData: () => 'car' }
  fireEvent.dragStart(screen.getByRole('button', { name: 'car' }), { dataTransfer: carried })
  fireEvent.dragOver(screen.getByRole('button', { name: 'garage' }), { dataTransfer: carried })
  fireEvent.drop(screen.getByRole('button', { name: 'garage' }), { dataTransfer: carried })
  expect(carried.setData).toHaveBeenCalledWith('application/x-wolf-project', 'car')
  expect(listed()).toEqual(['car', 'garage', 'house'])

  await user.click(screen.getByRole('button', { name: 'More for garage' }))
  await user.click(screen.getByRole('button', { name: 'Rename garage' }))
  await user.clear(screen.getByLabelText('New name for garage'))
  await user.keyboard('shed{Enter}')
  rerender(draw([{ name: 'car' }, { name: 'shed' }, { name: 'house' }, { name: 'attic' }]))
  // A project new to the hand goes after the placed ones.
  expect(listed()).toEqual(['car', 'shed', 'house', 'attic'])
})

test('a tool used from behind More puts the rest away', async () => {
  const user = userEvent.setup()
  const on = sidebar()
  await user.click(screen.getByRole('button', { name: 'More for car' }))
  expect(screen.getByRole('button', { name: 'More for car' }).getAttribute('aria-expanded')).toBe('true')
  await user.click(screen.getByRole('button', { name: 'Archive car' }))
  expect(on.onArchive).toHaveBeenCalledWith('car', true)
  expect(screen.getByRole('button', { name: 'More for car' }).getAttribute('aria-expanded')).toBe('false')
})

test('a project renamed keeps its pin and how it was folded', async () => {
  const user = userEvent.setup()
  const on = handlers()
  const draw = (projects: typeof PROJECTS) => (
    <Sidebar open projects={projects} sessions={[]} jobs={0} {...on} />
  )
  const { rerender } = render(draw(PROJECTS))
  await user.click(screen.getByRole('button', { name: 'Pin house' }))
  await user.click(screen.getByRole('button', { name: 'house' }))
  await user.click(screen.getByRole('button', { name: 'Rename house' }))
  await user.clear(screen.getByLabelText('New name for house'))
  await user.keyboard('villa{Enter}')
  rerender(draw([{ name: 'car' }, { name: 'garage' }, { name: 'villa' }]))

  expect(listed()).toEqual(['villa', 'car', 'garage'])
  expect(screen.getByRole('button', { name: 'villa' }).getAttribute('aria-expanded')).toBe('true')
})

test('a pinned session goes first in its project, whatever was touched last', async () => {
  const user = userEvent.setup()
  sidebar()
  const car = screen.getByRole('button', { name: 'car' }).closest('li') as HTMLElement
  // Its sessions, then the row that starts one more.
  const rows = () => within(car).getAllByRole('listitem').map((row) => row.querySelector('button')?.textContent)
  expect(rows()).toEqual(['Clean the seats', 'New session', 'New session'])
  await user.click(within(car).getByRole('button', { name: 'Pin New session' }))
  expect(rows()).toEqual(['New session', 'Clean the seats', 'New session'])
  expect(within(car).getByRole('button', { name: 'Unpin New session' })).toBeTruthy()
})

test('a session is picked by its title and started from its project', async () => {
  const user = userEvent.setup()
  const { onSelect, onOpen } = sidebar()
  await user.click(screen.getByRole('button', { name: 'Fix the tap' }))
  expect(onSelect).toHaveBeenCalledWith('s3')
  await user.click(screen.getByRole('button', { name: 'New session in garage' }))
  expect(onOpen).toHaveBeenCalledWith('garage')
})

test('a session is renamed in place, and keeps its name when nothing new is typed', async () => {
  const user = userEvent.setup()
  const { onRenameSession } = sidebar()
  await user.click(screen.getByRole('button', { name: 'Rename Clean the seats' }))
  const field = screen.getByLabelText('New name for Clean the seats') as HTMLInputElement
  expect([field.value, field.maxLength]).toEqual(['Clean the seats', 60])
  await user.keyboard('{Enter}')
  await user.click(screen.getByRole('button', { name: 'Rename Clean the seats' }))
  await user.keyboard('Something else{Escape}')
  expect(onRenameSession).not.toHaveBeenCalled()

  await user.click(screen.getByRole('button', { name: 'Rename Clean the seats' }))
  await user.keyboard(' The Bonnie situation {Enter}')
  expect(onRenameSession).toHaveBeenCalledWith('s2', 'The Bonnie situation')
  // One that has no prompt yet starts from an empty field.
  await user.click(screen.getByRole('button', { name: 'Rename New session' }))
  expect((screen.getByLabelText('New name for New session') as HTMLInputElement).value).toBe('')
})

test('closing a session asks first, in a window, and Escape keeps it', async () => {
  const user = userEvent.setup()
  const { onClose } = sidebar()
  await user.click(screen.getByRole('button', { name: 'Close Clean the seats' }))
  expect(screen.getByRole('alertdialog').textContent).toContain('its conversation is erased')
  await user.keyboard('{Escape}')
  expect(onClose).not.toHaveBeenCalled()

  await user.click(screen.getByRole('button', { name: 'Close Clean the seats' }))
  await user.click(screen.getByRole('button', { name: 'Close it' }))
  expect(onClose).toHaveBeenCalledWith('s2')
})

test('a project is made, renamed in place, and binned only after the window says so', async () => {
  const user = userEvent.setup()
  const { onCreate, onRename, onDelete } = sidebar()
  await user.click(screen.getByRole('button', { name: 'New project' }))
  await user.type(screen.getByLabelText('Name of the new project'), ' shed {Enter}')
  expect(onCreate).toHaveBeenCalledWith('shed')

  await user.click(screen.getByRole('button', { name: 'Rename car' }))
  await user.clear(screen.getByLabelText('New name for car'))
  await user.keyboard('chevy-nova{Enter}')
  expect(onRename).toHaveBeenCalledWith('car', 'chevy-nova')

  await user.click(screen.getByRole('button', { name: 'Bin house' }))
  await user.click(screen.getByRole('button', { name: 'Keep it' }))
  expect(onDelete).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: 'Bin house' }))
  await user.click(screen.getByRole('button', { name: 'Bin it' }))
  expect(onDelete).toHaveBeenCalledWith('house')
})

test('the search finds a project by its name or by a session in it', async () => {
  const user = userEvent.setup()
  sidebar()
  await user.type(screen.getByLabelText('Find a project or a session'), 'tap')
  expect(screen.getByRole('button', { name: 'house' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'car' })).toBeNull()
  await user.clear(screen.getByLabelText('Find a project or a session'))
  await user.type(screen.getByLabelText('Find a project or a session'), 'zzz')
  expect(screen.getByText('Nothing matches “zzz”.')).toBeTruthy()
})

test('a session says before its name that it waits, works in the background or holds something unread', () => {
  const sessions: SessionInfo[] = [
    { ...session('s4', 'car', 'Order the parts', 40), unread: true, waiting: true },
    { ...session('s2', 'car', 'Clean the seats', 20), unread: true },
    { ...session('s1', 'car', 'Check the oil', 10), unread: true, job: 'Morning' },
    { ...session('s5', 'car', 'Compare the tyres', 5), background: true },
  ]
  render(<Sidebar open projects={PROJECTS} sessions={sessions} selected="s2" jobs={0} {...handlers()} />)
  const row = (title: string) => screen.getByText(title).closest('li') as HTMLElement
  expect(within(row('Order the parts')).getByText('Waiting for your answer')).toBeTruthy()
  expect(within(row('Check the oil')).getByText('Not read yet')).toBeTruthy()
  expect(within(row('Compare the tyres')).getByText('Work in the background')).toBeTruthy()
  expect(within(row('Check the oil')).getByText('Started by the job “Morning”')).toBeTruthy()
  // The one being looked at is being read.
  expect(within(row('Clean the seats')).queryByText('Not read yet')).toBeNull()
})

test('the analytics and the jobs are asked for from the top of the sidebar, the jobs saying how many', async () => {
  const { onBoard } = sidebar()
  await userEvent.click(screen.getByRole('button', { name: 'Analytics' }))
  await userEvent.click(screen.getByRole('button', { name: 'Scheduled jobs, 2' }))
  expect(onBoard.mock.calls).toEqual([['analytics'], ['jobs']])
})

test('a board that comes late is reached for before it is pressed, with the pointer or the keyboard', async () => {
  const user = userEvent.setup()
  const { onReach } = sidebar()
  await user.hover(screen.getByRole('button', { name: 'Analytics' }))
  act(() => screen.getByRole('button', { name: 'Health' }).focus())
  expect(onReach.mock.calls).toEqual([['analytics'], ['health']])
})

test('a project and a session are archived from their rows', async () => {
  const user = userEvent.setup()
  const { onArchive, onArchiveSession } = sidebar()
  await user.click(screen.getByRole('button', { name: 'Archive car' }))
  expect(onArchive).toHaveBeenCalledWith('car', true)
  await user.click(screen.getByRole('button', { name: 'Archive Clean the seats' }))
  expect(onArchiveSession).toHaveBeenCalledWith('s2', true)
})

test('what is archived leaves the list for a folded section at its end, and comes back from it', async () => {
  const user = userEvent.setup()
  const on = handlers()
  const projects = [{ name: 'car' }, { name: 'garage' }, { name: 'house', archived: true }]
  const sessions = SESSIONS.map((one) => (one.id === 's2' ? { ...one, archived: true } : one))
  const draw = () => render(<Sidebar open projects={projects} sessions={sessions} jobs={0} {...on} />)
  draw()
  expect(listed()).toEqual(['car', 'garage'])
  expect(screen.queryByText('Clean the seats')).toBeNull()
  // A session of an archived project waits with it: it comes back when the project does.
  expect(screen.queryByText('Fix the tap')).toBeNull()

  await user.click(screen.getByRole('button', { name: 'Archived, 2', expanded: false }))
  expect(screen.queryByText('Fix the tap')).toBeNull()
  await user.click(screen.getByRole('button', { name: 'house', expanded: false }))
  await user.click(screen.getByRole('button', { name: 'Fix the tap' }))
  expect(on.onSelect).toHaveBeenCalledWith('s3')
  expect(screen.queryByRole('button', { name: 'Bring back Fix the tap' })).toBeNull()
  await user.click(screen.getByRole('button', { name: 'Bring back house' }))
  expect(on.onArchive).toHaveBeenCalledWith('house', false)
  await user.click(screen.getByRole('button', { name: 'Clean the seats' }))
  expect(on.onSelect).toHaveBeenCalledWith('s2')
  await user.click(screen.getByRole('button', { name: 'Bring back Clean the seats' }))
  expect(on.onArchiveSession).toHaveBeenCalledWith('s2', false)
  cleanup()

  draw()
  expect(screen.getByRole('button', { name: 'Archived, 2' }).getAttribute('aria-expanded')).toBe('true')
})

test('the search looks in the archive too, and opens it on what it finds', async () => {
  const user = userEvent.setup()
  const sessions = SESSIONS.map((one) => (one.id === 's2' ? { ...one, archived: true } : one))
  render(<Sidebar open projects={PROJECTS} sessions={sessions} jobs={0} {...handlers()} />)
  await user.type(screen.getByLabelText('Find a project or a session'), 'seats')
  expect(screen.getByRole('button', { name: 'Archived, 1', expanded: true })).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Clean the seats' })).toBeTruthy()
  expect(screen.queryByText('Nothing matches “seats”.')).toBeNull()
  await user.clear(screen.getByLabelText('Find a project or a session'))
  await user.type(screen.getByLabelText('Find a project or a session'), 'zzz')
  expect(screen.queryByRole('button', { name: /^Archived/ })).toBeNull()
  expect(screen.getByText('Nothing matches “zzz”.')).toBeTruthy()
})

test('the search finds a session of an archived project, and unfolds the project on it', async () => {
  const user = userEvent.setup()
  render(<Sidebar open projects={[{ name: 'house', archived: true }]} sessions={SESSIONS} jobs={0} {...handlers()} />)
  await user.type(screen.getByLabelText('Find a project or a session'), 'tap')
  expect(screen.getByRole('button', { name: 'house', expanded: true })).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Fix the tap' })).toBeTruthy()
})

test('the way out is at the foot, only where there is a login to leave', async () => {
  const user = userEvent.setup()
  sidebar()
  expect(screen.queryByRole('button', { name: 'Log out' })).toBeNull()
  cleanup()

  const onLogout = vi.fn()
  render(<Sidebar open projects={PROJECTS} sessions={SESSIONS} jobs={0} {...handlers()} onLogout={onLogout} />)
  await user.click(screen.getByRole('button', { name: 'Log out' }))
  expect(onLogout).toHaveBeenCalledOnce()
})

test('a project shared says with whom, and only its owner renames, archives or bins it', async () => {
  const user = userEvent.setup()
  const winston = { id: 'admin', name: 'Winston' }
  const mia = { id: 'm1', name: 'Mia' }
  const projects = [
    { name: 'car', owner: 'admin', members: ['m1'] },
    { name: 'house', owner: 'm1', members: ['admin'] },
    { name: 'shed', owner: 'm1', members: ['admin'], archived: true },
  ]
  render(
    <Crew value={{ me: winston, people: [winston, mia] }}>
      <Sidebar open projects={projects} sessions={[]} jobs={0} {...handlers()} />
    </Crew>,
  )
  expect(screen.getByText('Shared with Mia')).toBeTruthy()
  expect(screen.getByText('Shared by Mia')).toBeTruthy()
  for (const tool of ['Rename', 'Archive', 'Bin']) {
    expect(screen.getByRole('button', { name: `${tool} car` })).toBeTruthy()
    expect(screen.queryByRole('button', { name: `${tool} house` })).toBeNull()
  }
  await user.click(screen.getByRole('button', { name: /archived/i }))
  expect(screen.queryByRole('button', { name: 'Bin shed' })).toBeNull()

  await user.click(screen.getByRole('button', { name: 'Share house' }))
  expect(await screen.findByRole('dialog', { name: 'Share house' })).toBeTruthy()
})

test('with no login there is nobody to share with, and no account', () => {
  sidebar()
  expect(screen.queryByRole('button', { name: /^Share/ })).toBeNull()
  expect(screen.queryByRole('button', { name: /^Account/ })).toBeNull()
  expect(screen.getByRole('button', { name: 'Rename car' })).toBeTruthy()
})

test('the settings are there for the administrator, or for anybody where there is no login', async () => {
  const user = userEvent.setup()
  const on = sidebar()
  await user.click(screen.getByRole('button', { name: 'Settings' }))
  expect(on.onBoard).toHaveBeenCalledWith('settings')
  cleanup()
  const shown = (id: string) => {
    render(
      <Crew value={{ me: { id, name: 'Mia' }, people: [] }}>
        <Sidebar open projects={PROJECTS} sessions={SESSIONS} jobs={0} {...handlers()} />
      </Crew>,
    )
    const found = screen.queryByRole('button', { name: 'Settings' }) !== null
    cleanup()
    return found
  }
  expect([shown('admin'), shown('m1')]).toEqual([true, false])
})
