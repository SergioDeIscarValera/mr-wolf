import type { SessionInfo } from '@/contracts.gen'

/** How the projects at work are listed, the pinned ones always first. */
export type Order = 'activity' | 'alphabet' | 'manual'

export const ORDERS: readonly Order[] = ['activity', 'alphabet', 'manual']

// As a person reads names: "beta" before "Car", "v2" before "v10".
export const alphabet = new Intl.Collator(undefined, { sensitivity: 'base', numeric: true })

interface Listed {
  name: string
  pinned: boolean
  sessions: SessionInfo[]
}

const latest = ({ sessions }: Listed) => Math.max(0, ...sessions.map(({ active_at }) => active_at ?? 0))

/**
 * The projects pinned first, then by `order`, then by name: by name too are the ones the
 * `manual` order does not place yet, after those it does.
 */
export function ordered<T extends Listed>(projects: T[], order: Order, manual: string[]): T[] {
  const placed = new Map(manual.map((name, at) => [name, at]))
  const key = (project: T) =>
    order === 'activity' ? -latest(project) : order === 'manual' ? (placed.get(project.name) ?? manual.length) : 0
  return projects
    .map((project) => ({ project, key: key(project) }))
    .sort(
      (one, other) =>
        Number(other.project.pinned) - Number(one.project.pinned) ||
        one.key - other.key ||
        alphabet.compare(one.project.name, other.project.name),
    )
    .map(({ project }) => project)
}

/** `names` with `name` moved to where `to` stands: after it going down, before it going up. */
export function moved(names: string[], name: string, to: string): string[] {
  const from = names.indexOf(name)
  const rest = names.filter((one) => one !== name)
  const at = rest.indexOf(to)
  if (from < 0 || at < 0) return names
  rest.splice(from <= at ? at + 1 : at, 0, name)
  return rest
}
