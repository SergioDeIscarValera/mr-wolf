import type { Device, Topic } from '@/contracts.gen'
import { api } from '@/lib/api'
import sw from './sw.ts?worker&url'

/** Whether this browser takes notices: an iPhone does once the page is on its home screen. */
export type Reach = 'able' | 'install' | 'unable'

export function reach(): Reach {
  if ('PushManager' in window && 'serviceWorker' in navigator && 'Notification' in window) return 'able'
  return (navigator as { standalone?: boolean }).standalone === false ? 'install' : 'unable'
}

export interface Wanted {
  id: string
  topics: Topic[]
  mine: boolean
}

/** Has notices pushed to this browser, or sets anew which. Fails where its service refuses. */
export async function subscribe({ id, topics, mine }: Wanted) {
  await navigator.serviceWorker.register(sw)
  const { pushManager } = await navigator.serviceWorker.ready
  const { key } = await api.pushKey()
  const asked = { userVisibleOnly: true, applicationServerKey: key }
  const subscription = await pushManager.subscribe(asked).catch(async (error: Error) => {
    // One given for the key of a deployment that is no more.
    const old = error.name === 'InvalidStateError' && (await pushManager.getSubscription())
    if (!old) throw error
    await old.unsubscribe()
    return pushManager.subscribe(asked)
  })
  const { endpoint, keys } = subscription.toJSON() as { endpoint: string; keys: Pick<Device, 'p256dh' | 'auth'> }
  await api.putDevice(id, { endpoint, p256dh: keys.p256dh, auth: keys.auth, topics, mine })
}

export async function unsubscribe(id: string) {
  await api.dropDevice(id)
  const registration = await navigator.serviceWorker.getRegistration()
  await (await registration?.pushManager.getSubscription())?.unsubscribe()
}

/** Takes away the notice of a session that is now being looked at. */
export async function clearNotice(session: string) {
  const registration = await navigator.serviceWorker?.getRegistration()
  for (const notice of (await registration?.getNotifications({ tag: session })) ?? []) notice.close()
}
