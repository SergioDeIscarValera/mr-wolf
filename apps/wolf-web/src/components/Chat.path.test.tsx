import { cleanup, render, screen, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { Chat } from '@/components/Chat'
import type { SessionInfo } from '@/contracts.gen'
import { api } from '@/lib/api'

afterEach(cleanup)

const chat = (session: SessionInfo) => {
  vi.spyOn(api, 'stream').mockImplementation(() => ({ close: vi.fn() }) as unknown as WebSocket)
  render(<Chat session={session} onChange={() => undefined} onTurn={() => undefined} />)
  return within(screen.getByRole('navigation', { name: 'Where this session is' }))
}

test('the head of a chat names its project and then the session itself', () => {
  const path = chat({ id: 'a1', project: 'car', state: 'idle', title: 'Clean the trunk' })
  expect(path.getAllByRole('listitem').map((step) => step.textContent)).toEqual(['car', 'Clean the trunk'])
  expect(path.getByRole('heading', { name: 'Clean the trunk' }).closest('li')?.getAttribute('aria-current')).toBe('page')
})

test('a session with no name yet is called new in the head of its chat', () => {
  const path = chat({ id: 'a1', project: 'car', state: 'idle' })
  expect(path.getByRole('heading').textContent).toBe('New session')
})

test('a temporary chat has no path: it says what it is, and never the name its first prompt gave it', () => {
  vi.spyOn(api, 'stream').mockImplementation(() => ({ close: vi.fn() }) as unknown as WebSocket)
  render(<Chat session={{ id: 'a1', project: null, state: 'idle', title: 'Name a boat' }} onChange={() => undefined} onTurn={() => undefined} />)
  expect(screen.getByRole('heading').textContent).toBe('Temporary chat')
  expect(screen.queryByRole('navigation')).toBeNull()
})
