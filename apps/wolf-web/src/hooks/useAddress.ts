import { useCallback, useEffect, useEffectEvent, useLayoutEffect, useRef, useState } from 'react'
import { type Address, addressOf, readAddress } from '@/lib/address'

/**
 * The address of the page names what is `shown`, and an address opened, reloaded or gone back to
 * is handed to `answer` once the workspace is `loaded`. Until answered, the address stays as typed.
 * One that a notice names is answered once `renew` has read what there is: the page may have slept.
 * Returns what to call when the person moves on, so the move is a step back can undo, and an
 * address not answered yet no longer takes them anywhere.
 */
export function useAddress(shown: Address, loaded: boolean, answer: (asked: Address) => unknown, renew: () => Promise<unknown>) {
  const [asked, setAsked] = useState<Address | undefined>(() => readAddress(location.pathname))
  const moving = useRef(false)
  const answering = useEffectEvent((address: Address) => answer(address))
  const renewing = useEffectEvent(renew)

  useEffect(() => {
    const back = () => setAsked(readAddress(location.pathname))
    const told = ({ data }: MessageEvent<{ open: string }>) =>
      void renewing().finally(() => {
        history.pushState(null, '', data.open)
        back()
      })
    const worker = navigator.serviceWorker as ServiceWorkerContainer | undefined
    addEventListener('popstate', back)
    worker?.addEventListener('message', told)
    return () => {
      removeEventListener('popstate', back)
      worker?.removeEventListener('message', told)
    }
  }, [])

  // As it is drawn, not after: a press in between would be taken back.
  useLayoutEffect(() => {
    if (!asked || !loaded) return
    void Promise.resolve(answering(asked)).finally(() => setAsked(undefined))
  }, [asked, loaded])

  const path = addressOf(shown)
  useEffect(() => {
    if (asked || path === location.pathname) return
    history[moving.current ? 'pushState' : 'replaceState'](null, '', path)
    moving.current = false
  }, [asked, path])

  return useCallback(() => {
    moving.current = true
    setAsked(undefined)
  }, [])
}
