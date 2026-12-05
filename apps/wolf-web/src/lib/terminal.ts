import type TerminalView from '@/components/TerminalView'

type View = typeof TerminalView

let view: View | undefined
let loading: Promise<View> | undefined

/**
 * Fetches the terminal, emulator and all, once. Called where a person is about to reach for
 * it, so it is there when they do; a chunk that failed to arrive is asked for again next time.
 */
export function preloadTerminal(): Promise<View> {
  loading ??= import('@/components/TerminalView').then(
    (module) => (view = module.default),
    (error: unknown) => {
      loading = undefined
      throw error
    },
  )
  return loading
}

/** The terminal, when it has arrived. */
export const loadedTerminal = (): View | undefined => view
