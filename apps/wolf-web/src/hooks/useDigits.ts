import { useEffect, useEffectEvent } from 'react'

/** Calls `onDigit` with the number pressed on the keyboard, from 1 to 9, unless it is being written somewhere. */
export function useDigits(onDigit: (digit: number) => void) {
  const press = useEffectEvent(({ key, target, ctrlKey, metaKey, altKey }: KeyboardEvent) => {
    if (ctrlKey || metaKey || altKey || !/^[1-9]$/.test(key)) return
    if (target instanceof Element && target.closest('input, textarea, [contenteditable], [role=dialog]')) return
    onDigit(Number(key))
  })
  useEffect(() => {
    document.addEventListener('keydown', press)
    return () => document.removeEventListener('keydown', press)
  }, [])
}
