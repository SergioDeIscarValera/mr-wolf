import { expect, test } from 'vitest'
import type { SessionInfo } from '@/contracts.gen'
import { needy, standingOf, takesOver } from '@/lib/control'

const session = (id: string, more: Partial<SessionInfo> = {}): SessionInfo => ({ id, project: 'car', state: 'idle', ...more })
const asking = { state: 'busy', waiting: true } as const

test('a session stands as what it wants of the person, before what it does', () => {
  expect(standingOf(session('a', asking))).toBe('waiting')
  expect(standingOf(session('a', { state: 'busy', unread: true }))).toBe('working')
  expect(standingOf(session('a', { unread: true, background: true }))).toBe('finished')
  expect(standingOf(session('a', { background: true }))).toBe('working')
  expect(standingOf(session('a'))).toBe('idle')
})

test('the next is a question before news, and of each the one that has waited longest', () => {
  const sessions = [
    session('news', { unread: true, active_at: 1 }),
    session('late', { ...asking, active_at: 9 }),
    session('early', { ...asking, active_at: 5 }),
    session('quiet'),
  ]
  expect(needy(sessions).map(({ id }) => id)).toEqual(['early', 'late', 'news'])
  expect(needy(sessions, 'early').map(({ id }) => id)).toEqual(['late', 'news'])
})

test('a question takes the place of a session that does not wait, and news only of one at work', () => {
  const question = session('q', asking)
  const news = session('n', { unread: true })
  const shown = { working: session('s', { state: 'busy' }), idle: session('s'), waiting: session('s', asking) }
  expect(takesOver([question], shown.working)).toBe('q')
  expect(takesOver([question], shown.idle)).toBe('q')
  expect(takesOver([question, news], shown.waiting)).toBeUndefined()
  expect(takesOver([news], shown.working)).toBe('n')
  expect(takesOver([news], shown.idle)).toBeUndefined()
})
