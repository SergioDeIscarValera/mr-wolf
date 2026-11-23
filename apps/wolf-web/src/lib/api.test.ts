import { expect, test, vi } from 'vitest'
import { ApiError, api } from '@/lib/api'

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

test('a problem from the API is thrown with its status and code', async () => {
  reply(409, { code: 'turn_running', message: 'A turn is already running in this session.' })
  const error = await api.send('a1', { type: 'cancel' }).catch((thrown: unknown) => thrown)
  expect(error).toBeInstanceOf(ApiError)
  expect(error).toMatchObject({ status: 409, code: 'turn_running', message: /already running/ })
})
