import { expect, test, vi } from 'vitest'
import type { Notice } from '@/contracts.gen'
import { shown } from './shown'

const ABOUT = { session: 'a1', project: 'car', title: 'Clean the seats' }

test('a notice says where it comes from, what it wants, and opens its session', () => {
  const question: Notice = { kind: 'question', text: 'Which colour?', ...ABOUT }
  expect(shown(question)).toMatchObject({
    title: 'car · I need an answer',
    body: 'Which colour?',
    tag: 'a1',
    data: '/car/a1',
    requireInteraction: true,
  })
  expect(shown({ ...question, kind: 'finished', text: '' })).toMatchObject({ body: 'Clean the seats', requireInteraction: false })
})

test('a temporary chat has no address to open, and the machine is no session', () => {
  expect(shown({ kind: 'finished', text: 'Done.', session: 'a1', project: null })).toMatchObject({ title: 'Done', data: undefined })
  expect(shown({ kind: 'disk', text: '91%' })).toMatchObject({ body: expect.stringContaining('91%'), tag: 'disk' })
})

test('it is told in the language of the device', () => {
  vi.spyOn(navigator, 'language', 'get').mockReturnValue('es-ES')
  expect(shown({ kind: 'permission', text: 'Bash: ls', ...ABOUT }).title).toBe('car · Necesito su permiso')
})
