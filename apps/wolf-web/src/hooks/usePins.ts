import { useCallback } from 'react'
import { useStored } from '@/hooks/useStored'

export interface Pins {
  projects: string[]
  sessions: string[]
}

const NONE: Pins = { projects: [], sessions: [] }

/** The projects, by name, and the sessions, by id, that this browser keeps at the top of their lists. */
export function usePins() {
  const [pins, store] = useStored('wolf.sidebar.pins', NONE)
  const toggle = useCallback(
    (kind: keyof Pins, id: string) =>
      store((held) => ({
        ...held,
        [kind]: held[kind].includes(id) ? held[kind].filter((one) => one !== id) : [...held[kind], id],
      })),
    [store],
  )
  const rename = useCallback(
    (project: string, next: string) =>
      store((held) => ({ ...held, projects: held.projects.map((one) => (one === project ? next : one)) })),
    [store],
  )
  return { pins, toggle, rename }
}

/** Orders a list with what is pinned first, and leaves the rest of the order to whoever comes next. */
export const pinnedFirst =
  <T,>(pinned: (one: T) => boolean) =>
  (one: T, other: T) =>
    Number(pinned(other)) - Number(pinned(one))
