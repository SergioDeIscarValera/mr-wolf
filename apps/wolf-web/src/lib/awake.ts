/**
 * Keeps the screen on until what it returns is called. The browser lets it go whenever the page is
 * left, so it is asked for again each time the person comes back.
 */
export function stayAwake() {
  let held: Promise<WakeLockSentinel | undefined> | undefined
  const hold = () => {
    if (!document.hidden) held = navigator.wakeLock?.request('screen').catch(() => undefined)
  }
  hold()
  document.addEventListener('visibilitychange', hold)
  return () => {
    document.removeEventListener('visibilitychange', hold)
    void held?.then((lock) => lock?.release())
  }
}
