import type { Greeting } from '@/contracts.gen'
import { api } from '@/lib/api'
import { language } from '@/lib/i18n'

export interface Recorded extends Greeting {
  sound: ArrayBuffer
}

let ready: Promise<Recorded> | undefined

async function record(): Promise<Recorded> {
  const offered = await api.greetings(language())
  const greeting = offered[Math.floor(Math.random() * offered.length)]
  return { ...greeting, sound: await api.greeting(greeting.id) }
}

/** Has something to pick up with at hand, so that a call is answered at once. */
export function prepareGreeting() {
  ready ??= record()
  ready.catch(() => (ready = undefined))
}

/** What was prepared, for one call: the next one gets another. */
export function takeGreeting(): Promise<Recorded> {
  const taken = ready ?? record()
  ready = undefined
  return taken
}
