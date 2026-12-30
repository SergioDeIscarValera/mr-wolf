import { beforeEach, expect, test, vi } from 'vitest'
import { api } from '@/lib/api'
import { prepareGreeting, takeGreeting } from '@/lib/call/greeting'

const OFFERED = [
  { id: 'g1', text: 'I solve problems.' },
  { id: 'g2', text: 'Keep up.' },
]

beforeEach(() => {
  vi.spyOn(api, 'greetings').mockReset().mockResolvedValue(OFFERED)
  vi.spyOn(api, 'greeting').mockReset().mockResolvedValue(new ArrayBuffer(4))
})

test('one is at hand before anybody calls, and the next call gets another', async () => {
  prepareGreeting()
  prepareGreeting()
  const { id, text } = await takeGreeting()
  expect(OFFERED).toContainEqual({ id, text })
  expect(api.greeting).toHaveBeenCalledTimes(1)
  await takeGreeting()
  expect(api.greeting).toHaveBeenCalledTimes(2)
})

test('one that could not be had is asked for again', async () => {
  vi.mocked(api.greeting).mockRejectedValueOnce(new Error('away'))
  prepareGreeting()
  await vi.waitFor(async () => {
    prepareGreeting()
    expect(await takeGreeting()).toMatchObject({ sound: new ArrayBuffer(4) })
  })
})
