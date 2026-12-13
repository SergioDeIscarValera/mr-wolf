import type { Analytics } from '@/contracts.gen'
import { weekday } from '@/lib/analytics/format'

/** Work by day of the week (Monday first) and hour of the day, on the person's own clock. */
export interface Week {
  calls: number[][]
  replies: number[][]
}

export function week({ tools, tokens }: Analytics): Week {
  const grid = () => Array.from({ length: 7 }, () => new Array<number>(24).fill(0))
  const calls = grid()
  const replies = grid()
  const add = (into: number[][], hour: number, count: number) => {
    const date = new Date(hour * 1000)
    into[weekday(date)][date.getHours()] += count
  }
  for (const { hour, calls: count } of tools) add(calls, hour, count)
  for (const { hour, replies: count } of tokens) add(replies, hour, count)
  return { calls, replies }
}
