import type { Analytics } from '@/contracts.gen'
import { type Faces, type Iso, type Projected, iso, prism } from '@/lib/analytics/iso'
import { sqrt } from '@/lib/analytics/scale'
import { dayOf, tokenSum } from '@/lib/analytics/slice'

const TALLEST = 9
const INSET = 0.14

export interface Block {
  /** Which of the days, from the first, and the hour of that day on the person's clock. */
  day: number
  hour: number
  at: number
  tokens: number
  byModel: Map<string, number>
  calls: number
  /** The model that spent the most in it. */
  model: string
}

/** Every hour that saw work, as a block standing on its day and its hour, back ones first. */
export function city({ tokens, tools }: Analytics, days: number[]): Block[] {
  const index = new Map(days.map((day, slot) => [day, slot]))
  const blocks = new Map<string, Block>()
  const block = (hour: number) => {
    const day = index.get(dayOf(hour))
    if (day === undefined) return undefined
    const local = new Date(hour * 1000).getHours()
    const key = `${day}:${local}`
    if (!blocks.has(key)) blocks.set(key, { day, hour: local, at: hour, tokens: 0, byModel: new Map(), calls: 0, model: '' })
    return blocks.get(key)
  }
  for (const row of tokens) {
    const found = block(row.hour)
    if (!found) continue
    const spent = tokenSum(row.tokens)
    found.tokens += spent
    found.byModel.set(row.model, (found.byModel.get(row.model) ?? 0) + spent)
  }
  for (const row of tools) {
    const found = block(row.hour)
    if (found) found.calls += row.calls
  }
  return [...blocks.values()]
    .map((found) => ({ ...found, model: [...found.byModel].sort(([, one], [, other]) => other - one)[0]?.[0] ?? '' }))
    .sort((one, other) => one.day + one.hour - (other.day + other.hour) || one.day - other.day)
}

export interface Skyline {
  /** The block that spent the most. */
  peak?: Block
  /** How far the towers reach above the back corner of the floor, at scale one. */
  above: number
  faces: (projection: Iso, block: Block) => Faces
  roof: (projection: Iso, block: Block) => Projected
}

/** The blocks as towers, each as tall as what it spent. */
export function skyline(blocks: Block[]): Skyline {
  const peak = blocks.reduce<Block | undefined>((best, block) => (!best || block.tokens > best.tokens ? block : best), undefined)
  const rise = sqrt([0, Math.max(1, peak?.tokens ?? 0)], [0.12, TALLEST])
  return {
    peak,
    above: Math.max(0, ...blocks.map((block) => -iso(1).at(block.day + 1, block.hour + 1, rise(block.tokens))[1])),
    faces: (projection, block) => prism(projection, block.day + INSET, block.hour + INSET, 1 - 2 * INSET, 1 - 2 * INSET, 0, rise(block.tokens)),
    roof: ({ at }, block) => at(block.day + 0.5, block.hour + 0.5, rise(block.tokens)),
  }
}
