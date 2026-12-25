import { expect, test, vi } from 'vitest'
import { ApiError, UNAUTHENTICATED, api } from '@/lib/api'

function reply(status: number, body?: unknown) {
  const response = new Response(body === undefined ? null : JSON.stringify(body), { status })
  return vi.spyOn(globalThis, 'fetch').mockResolvedValue(response)
}

test('a command is posted as JSON and an empty reply is fine', async () => {
  const fetch = reply(202)
  await api.send('a1', { type: 'prompt', text: 'Clean the car.' })
  expect(fetch).toHaveBeenCalledWith('/api/sessions/a1/commands', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: '{"type":"prompt","text":"Clean the car."}',
  })
})

test('a command says from which device it comes, once it gets notices', async () => {
  const fetch = reply(204)
  localStorage.setItem('wolf.notices', '{"id":"d1"}')
  await api.send('a1', { type: 'cancel' })
  expect(fetch.mock.lastCall?.[1]?.headers).toMatchObject({ 'x-wolf-device': 'd1' })
})

test('a problem from the API is thrown with its status and code', async () => {
  reply(409, { code: 'turn_running', message: 'A turn is already running in this session.' })
  const error = await api.send('a1', { type: 'cancel' }).catch((thrown: unknown) => thrown)
  expect(error).toBeInstanceOf(ApiError)
  expect(error).toMatchObject({ status: 409, code: 'turn_running', message: /already running/ })
})

test('a call the API refuses for lack of a login tells the whole page', async () => {
  const told = vi.fn()
  window.addEventListener(UNAUTHENTICATED, told)
  reply(401, { code: 'unauthenticated', message: 'Log in first.' })
  await api.projects().catch(() => undefined)
  reply(401, { code: 'wrong_password', message: 'That is not the password.' })
  await api.login('please').catch(() => undefined)
  expect(told).toHaveBeenCalledTimes(1)
  window.removeEventListener(UNAUTHENTICATED, told)
})
