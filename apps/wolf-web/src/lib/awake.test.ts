import { afterEach, expect, test, vi } from 'vitest'
import { stayAwake } from '@/lib/awake'

afterEach(() => vi.unstubAllGlobals())

test('the screen is held again when the person comes back, and let go once', async () => {
  const release = vi.fn()
  const request = vi.fn(async () => ({ release }))
  let hidden = false
  vi.stubGlobal('navigator', { wakeLock: { request } })
  vi.spyOn(document, 'hidden', 'get').mockImplementation(() => hidden)
  const seen = (now: boolean) => {
    hidden = !now
    document.dispatchEvent(new Event('visibilitychange'))
  }
  const letSleep = stayAwake()
  seen(false)
  expect(request).toHaveBeenCalledTimes(1)
  seen(true)
  expect(request).toHaveBeenCalledTimes(2)
  letSleep()
  await vi.waitFor(() => expect(release).toHaveBeenCalledOnce())
  seen(true)
  expect(request).toHaveBeenCalledTimes(2)
})
