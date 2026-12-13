import { ranked, totalBy } from '@/lib/analytics/slice'

export interface Node {
  column: number
  key: string
  value: number
  y: number
  height: number
}

export interface Ribbon {
  from: Node
  to: Node
  value: number
  /** Where it leaves its first node and reaches its second, from their tops. */
  out: number
  into: number
  width: number
  /** The key in the first column the whole path started from. */
  source: string
}

/**
 * Paths through columns as an alluvial diagram: each path is one row going `keys[0]` to
 * `keys[1]` and on, nodes stacked in each column from the largest down, ribbons as wide as the
 * rows they carry.
 */
export function alluvial(paths: string[][], height: number, gap = 8): { nodes: Node[]; ribbons: Ribbon[] } {
  const columns = paths[0]?.length ?? 0
  const scale = (height - gap * Math.max(...Array.from({ length: columns }, (_, column) => new Set(paths.map((path) => path[column])).size - 1), 0)) / Math.max(1, paths.length)
  const nodes: Node[] = []
  for (let column = 0; column < columns; column++) {
    let y = 0
    for (const key of ranked(totalBy(paths, (path) => path[column], () => 1))) {
      const value = paths.filter((path) => path[column] === key).length
      nodes.push({ column, key, value, y, height: value * scale })
      y += value * scale + gap
    }
  }
  const node = (column: number, key: string) => nodes.find((one) => one.column === column && one.key === key) as Node
  const sources = ranked(totalBy(paths, (path) => path[0], () => 1))
  const ribbons: Ribbon[] = []
  for (let column = 0; column < columns - 1; column++) {
    const counted = totalBy(paths, (path) => JSON.stringify([path[0], path[column], path[column + 1]]), () => 1)
    const pending = [...counted].map(([joined, value]) => {
      const [source, left, right] = JSON.parse(joined) as string[]
      return { source, from: node(column, left), to: node(column + 1, right), value, width: value * scale, out: 0, into: 0 }
    })
    const rank = (ribbon: (typeof pending)[number]) => sources.indexOf(ribbon.source)
    // Each end takes its ribbons in the order of the nodes at their other end: fewer crossings.
    const stack = (end: 'from' | 'to', other: 'from' | 'to', offset: 'out' | 'into') => {
      const taken = new Map<Node, number>()
      for (const ribbon of pending.toSorted((one, two) => one[other].y - two[other].y || rank(one) - rank(two))) {
        ribbon[offset] = taken.get(ribbon[end]) ?? 0
        taken.set(ribbon[end], ribbon[offset] + ribbon.width)
      }
    }
    stack('from', 'to', 'out')
    stack('to', 'from', 'into')
    ribbons.push(...pending)
  }
  return { nodes, ribbons }
}
