/** What runs with no page open: it shows the notices that are pushed, and opens what they are about. */
import type { Notice } from '@/contracts.gen'
import { shown } from './shown'

// What a service worker knows, which the types of a page do not.
interface Waiting extends Event {
  waitUntil: (work: Promise<unknown>) => void
}
interface Page {
  focus: () => Promise<unknown>
  postMessage: (message: unknown) => void
}
interface Scope {
  registration: ServiceWorkerRegistration
  clients: {
    matchAll: (which: { type: 'window'; includeUncontrolled: boolean }) => Promise<Page[]>
    openWindow: (path: string) => Promise<unknown>
  }
  skipWaiting: () => Promise<void>
  addEventListener: {
    (type: 'install', heard: (event: Waiting) => void): void
    (type: 'push', heard: (event: Waiting & { data: { json: () => Notice } }) => void): void
    (type: 'notificationclick', heard: (event: Waiting & { notification: Notification }) => void): void
  }
}
const worker = globalThis as unknown as Scope

worker.addEventListener('install', (event) => event.waitUntil(worker.skipWaiting()))

worker.addEventListener('push', (event) => {
  const { title, ...options } = shown(event.data.json())
  event.waitUntil(worker.registration.showNotification(title, options))
})

worker.addEventListener('notificationclick', (event) => {
  event.notification.close()
  event.waitUntil(open(event.notification.data as string | undefined))
})

/** Brings forward the page looked at last, on what the notice is about, or opens one. */
async function open(path?: string) {
  const [page] = await worker.clients.matchAll({ type: 'window', includeUncontrolled: true })
  if (!page) return worker.clients.openWindow(path ?? '/')
  if (path) page.postMessage({ open: path })
  return page.focus()
}
