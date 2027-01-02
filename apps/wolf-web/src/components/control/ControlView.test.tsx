import { act, cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ControlView } from '@/components/control/ControlView'
import type { LastSaid, Project, SessionInfo } from '@/contracts.gen'
import { api } from '@/lib/api'
import { Conversations } from '@/lib/conversations'

const PROJECTS: Project[] = [{ name: 'car' }, { name: 'bar' }, { name: 'old', archived: true }].map((one) => ({ path: one.name, ...one }))
const SESSIONS: SessionInfo[] = [
  { id: 'wash', project: 'car', state: 'busy', title: 'Wash the car' },
  { id: 'drinks', project: 'bar', state: 'idle', title: 'Serve the drinks' },
  { id: 'gone', project: 'old', state: 'idle', title: 'Long gone' },
]
const asking = (id: string) => SESSIONS.map((one) => (one.id === id ? { ...one, state: 'busy' as const, waiting: true } : one))

let heard: WebSocket
beforeEach(() => {
  vi.stubGlobal('ResizeObserver', function (tell: (entries: object[]) => void) {
    return { observe: () => tell([{ contentRect: { width: 1200 } }]), disconnect: () => {} }
  })
  const socket = () => ({ close: vi.fn() }) as unknown as WebSocket
  vi.spyOn(api, 'stream').mockImplementation(socket)
  vi.spyOn(api, 'machine').mockImplementation(socket)
  vi.spyOn(api, 'said').mockImplementation(() => (heard = socket()))
  vi.spyOn(api, 'wake').mockResolvedValue(undefined)
})
afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

const view = (sessions = SESSIONS, onSelect = vi.fn()) => (
  <ControlView projects={PROJECTS} sessions={sessions} conversations={conversations} onSelect={onSelect} onChange={vi.fn()} onHealth={vi.fn()} focused={false} onFocus={vi.fn()} />
)
const conversations = new Conversations(1)
const keep = (...ids: string[]) => localStorage.setItem('wolf.control', JSON.stringify(ids))
const cards = () => within(screen.getByRole('region', { name: 'Sessions in sight' })).getAllByRole('listitem').slice(0, -1)
const shown = () => within(screen.getByRole('region', { name: 'Sessions in sight' })).getByRole('button', { current: true }).getAttribute('aria-label')
const message = () => screen.getByLabelText('Message')

test('sessions of any project at work are added, and are there when the page is opened again', async () => {
  render(view())
  await userEvent.click(screen.getByRole('button', { name: 'Add sessions' }))
  const picker = screen.getByRole('dialog')
  expect(within(picker).queryByText('Long gone')).toBeNull()
  await userEvent.click(within(picker).getByRole('button', { name: /Serve the drinks/ }))
  await userEvent.click(within(picker).getByRole('button', { name: /Wash the car/ }))
  cleanup()
  render(view())
  expect(cards().map((card) => within(card).getAllByRole('button')[0].getAttribute('aria-label'))).toEqual(['Serve the drinks', 'Wash the car'])
  expect(shown()).toBe('Serve the drinks')
})

test('a card has words only when its session needs the person, and opens the chat of no other', () => {
  keep('wash', 'drinks')
  const { rerender } = render(view())
  const said: LastSaid[] = [{ session: 'drinks', kind: 'question', text: 'Lots of cream?' }]
  act(() => heard.onmessage?.({ data: JSON.stringify(said) } as MessageEvent))
  expect(within(cards()[1]).queryByText('Lots of cream?')).toBeNull()
  expect(screen.queryByRole('button', { name: /need you/ })).toBeNull()
  rerender(view(asking('drinks')))
  expect(within(cards()[1]).getByText('Lots of cream?')).toBeTruthy()
  expect(screen.getByRole('button', { name: /^1 need you/ })).toBeTruthy()
  expect(vi.mocked(api.stream).mock.calls.map(([id]) => id)).toEqual(['wash'])
})

test('a card pressed shows its chat ready to write, and one taken off only leaves the page', async () => {
  keep('wash', 'drinks')
  const asked = vi.spyOn(globalThis, 'fetch')
  render(view())
  await userEvent.click(screen.getByRole('button', { name: 'Serve the drinks' }))
  expect(shown()).toBe('Serve the drinks')
  expect(document.activeElement).toBe(message())
  await userEvent.click(screen.getByRole('button', { name: 'Take Wash the car off this page' }))
  expect(cards()).toHaveLength(1)
  expect(asked).not.toHaveBeenCalled()
})

test('a number shows the session in its place, unless it is being written', async () => {
  keep('wash', 'drinks')
  render(view())
  await userEvent.keyboard('2')
  expect(shown()).toBe('Serve the drinks')
  await userEvent.type(message(), '1')
  expect(shown()).toBe('Serve the drinks')
})

test('whoever asks comes up only while followed, and never over a message half written', async () => {
  keep('wash', 'drinks')
  vi.useFakeTimers({ shouldAdvanceTime: true })
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
  const { rerender } = render(view())
  rerender(view(asking('drinks')))
  act(() => void vi.advanceTimersByTime(3000))
  expect(shown()).toBe('Wash the car')

  await user.type(message(), 'And the tyres')
  await user.click(screen.getByRole('switch', { name: 'Follow whoever needs me' }))
  act(() => void vi.advanceTimersByTime(3000))
  expect(shown()).toBe('Wash the car')

  await user.clear(message())
  act(() => void vi.advanceTimersByTime(1000))
  expect(shown()).toBe('Serve the drinks')
})
