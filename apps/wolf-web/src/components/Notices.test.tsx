import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { Notices } from '@/components/Notices'
import { useNotices } from '@/hooks/useNotices'
import { api, DEVICE } from '@/lib/api'

const KEYS = { p256dh: 'open', auth: 'secret' }
const subscription = (endpoint: string) => ({ toJSON: () => ({ endpoint, keys: KEYS }), unsubscribe: vi.fn(async () => true) })
let push: { subscribe: ReturnType<typeof vi.fn>; getSubscription: ReturnType<typeof vi.fn> }
let permission: NotificationPermission

function Settings() {
  const notices = useNotices()
  return (
    <>
      <Notices open onClose={() => {}} notices={notices} />
      <output>{notices.offerable ? 'offered' : 'quiet'}</output>
    </>
  )
}
const main = () => screen.getByRole('switch', { name: 'Tell me on this device' })
const kept = () => JSON.parse(localStorage.getItem(DEVICE) ?? '{}')

beforeEach(() => {
  permission = 'granted'
  push = { subscribe: vi.fn(async () => subscription('https://push.test/1')), getSubscription: vi.fn(async () => null) }
  const registration = { pushManager: push }
  vi.stubGlobal('PushManager', class {})
  vi.stubGlobal('Notification', {
    get permission() {
      return permission
    },
    requestPermission: async () => permission,
  })
  Object.defineProperty(navigator, 'serviceWorker', {
    configurable: true,
    value: { register: vi.fn(), ready: Promise.resolve(registration), getRegistration: async () => registration },
  })
  vi.spyOn(api, 'pushKey').mockResolvedValue({ key: 'server' })
  vi.spyOn(api, 'putDevice').mockResolvedValue()
  vi.spyOn(api, 'dropDevice').mockResolvedValue()
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  Reflect.deleteProperty(navigator, 'serviceWorker')
})

test('a device is told of everything once turned on, then of what it chooses, then of nothing', async () => {
  const user = userEvent.setup()
  render(<Settings />)
  expect(screen.getByText('offered')).toBeTruthy()
  await user.click(main())
  await waitFor(() => expect(main().getAttribute('aria-checked')).toBe('true'))
  const { id } = kept()
  const device = { endpoint: 'https://push.test/1', ...KEYS, topics: ['waiting', 'finished', 'jobs', 'machine'], mine: false }
  expect(api.putDevice).toHaveBeenLastCalledWith(id, device)
  expect(push.subscribe).toHaveBeenCalledWith({ userVisibleOnly: true, applicationServerKey: 'server' })
  expect(screen.getByText('quiet')).toBeTruthy()

  await user.click(screen.getByRole('switch', { name: 'A scheduled job is done' }))
  await waitFor(() =>
    expect(api.putDevice).toHaveBeenLastCalledWith(id, { ...device, topics: ['waiting', 'finished', 'machine'] }),
  )
  await user.click(await screen.findByRole('switch', { name: /Only sessions I write to/ }))
  await waitFor(() => expect(vi.mocked(api.putDevice).mock.lastCall?.[1].mine).toBe(true))

  await waitFor(() => expect(main().hasAttribute('disabled')).toBe(false))
  await user.click(main())
  await waitFor(() => expect(api.dropDevice).toHaveBeenCalledWith(id))
  expect(main().getAttribute('aria-checked')).toBe('false')
  // What was chosen waits for the next time.
  expect(kept()).toMatchObject({ id: '', mine: true })
})

test('what keeps the notices from a device is said, and nothing is turned on', async () => {
  const user = userEvent.setup()
  permission = 'denied'
  const { unmount } = render(<Settings />)
  await user.click(main())
  expect((await screen.findByRole('alert')).textContent).toContain('settings of the page')

  permission = 'granted'
  push.subscribe.mockRejectedValue(new DOMException('push service error', 'AbortError'))
  await user.click(main())
  await waitFor(() => expect(screen.getByRole('alert').textContent).toContain('brave://settings/privacy'))
  unmount()

  vi.unstubAllGlobals()
  vi.stubGlobal('matchMedia', () => ({ matches: false }))
  Object.defineProperty(navigator, 'standalone', { configurable: true, value: false })
  render(<Settings />)
  await user.click(main())
  expect((await screen.findByRole('alert')).textContent).toContain('home screen')
  Reflect.deleteProperty(navigator, 'standalone')
  expect(main().getAttribute('aria-checked')).toBe('false')
  expect(api.putDevice).not.toHaveBeenCalled()
})

test('a device already told says again where it is reached, for the key the server has now', async () => {
  const old = subscription('https://push.test/old')
  push.getSubscription.mockResolvedValue(old)
  push.subscribe.mockRejectedValueOnce(new DOMException('another key', 'InvalidStateError'))
  localStorage.setItem(DEVICE, JSON.stringify({ id: 'd1', topics: ['waiting'], mine: true }))
  render(<Settings />)
  await waitFor(() =>
    expect(api.putDevice).toHaveBeenCalledWith('d1', { endpoint: 'https://push.test/1', ...KEYS, topics: ['waiting'], mine: true }),
  )
  expect(old.unsubscribe).toHaveBeenCalled()
  expect(main().getAttribute('aria-checked')).toBe('true')
})

test('a device whose person took the leave back in the browser is not on', () => {
  permission = 'denied'
  localStorage.setItem(DEVICE, JSON.stringify({ id: 'd1', topics: ['waiting'], mine: false }))
  render(<Settings />)
  expect(main().getAttribute('aria-checked')).toBe('false')
  expect(api.putDevice).not.toHaveBeenCalled()
})
