import { useCallback } from 'react'
import { useStored } from '@/hooks/useStored'
import { type Order, moved } from '@/lib/order'

interface Ordering {
  by: Order
  /** The projects as placed by hand, by name. */
  manual: string[]
}

/** How this browser lists the projects at work, and where its person placed each by hand. */
export function useOrder() {
  const [ordering, store] = useStored<Ordering>('wolf.sidebar.order', { by: 'alphabet', manual: [] })
  // Ordered by hand for the first time, they start where they were shown.
  const sortBy = useCallback(
    (by: Order, shown: string[]) =>
      store((held) => ({ by, manual: by === 'manual' && held.manual.length === 0 ? shown : held.manual })),
    [store],
  )
  const move = useCallback(
    (shown: string[], name: string, to: string) => store((held) => ({ ...held, manual: moved(shown, name, to) })),
    [store],
  )
  const rename = useCallback(
    (name: string, next: string) =>
      store((held) => ({ ...held, manual: held.manual.map((one) => (one === name ? next : one)) })),
    [store],
  )
  return { ordering, sortBy, move, rename }
}
