import type { ToolUse } from '@/contracts.gen'
import { groupBy, ranked, totalBy } from '@/lib/analytics/slice'

export const FAMILIES = ['shell', 'files', 'browser', 'web', 'wolf', 'agents', 'mcp'] as const
export type Family = (typeof FAMILIES)[number]

const BY_NAME: Record<string, Family> = {
  Bash: 'shell',
  BashOutput: 'shell',
  KillShell: 'shell',
  Monitor: 'shell',
  TaskStop: 'shell',
  Read: 'files',
  Write: 'files',
  Edit: 'files',
  MultiEdit: 'files',
  NotebookEdit: 'files',
  Glob: 'files',
  Grep: 'files',
  WebFetch: 'web',
  WebSearch: 'web',
  Agent: 'agents',
  Task: 'agents',
  Skill: 'agents',
  ToolSearch: 'agents',
  TodoWrite: 'agents',
}

export function familyOf(tool: string): Family {
  if (tool in BY_NAME) return BY_NAME[tool]
  if (/^mcp__wolf__/.test(tool)) return 'wolf'
  if (/^mcp__.*(chrome|browser)/i.test(tool)) return 'browser'
  return tool.startsWith('mcp__') ? 'mcp' : 'agents'
}

/** `mcp__claude-in-chrome__navigate` as it reads in a legend: navigate. */
export const toolName = (tool: string) => tool.replace(/^mcp__.+?__/, '')

export interface Branch {
  family: Family
  calls: number
  errors: number
  tools: { tool: string; calls: number; errors: number }[]
}

/** The tools under their families, the busiest first; past `leaves` a family's tail is folded. */
export function branches(uses: ToolUse[], leaves = 6): Branch[] {
  const calls = totalBy(uses, ({ tool }) => tool, ({ calls }) => calls)
  const errors = totalBy(uses, ({ tool }) => tool, ({ errors }) => errors)
  const grouped = groupBy(ranked(calls), familyOf)
  return FAMILIES.filter((family) => grouped.has(family)).map((family) => {
    const named = (grouped.get(family) ?? []).map((tool) => ({ tool, calls: calls.get(tool) ?? 0, errors: errors.get(tool) ?? 0 }))
    const rest = named.slice(leaves)
    const tools = rest.length
      ? [...named.slice(0, leaves), { tool: '', calls: rest.reduce((sum, { calls }) => sum + calls, 0), errors: rest.reduce((sum, { errors }) => sum + errors, 0) }]
      : named
    return {
      family,
      calls: tools.reduce((sum, { calls }) => sum + calls, 0),
      errors: tools.reduce((sum, { errors }) => sum + errors, 0),
      tools,
    }
  }).sort((one, other) => other.calls - one.calls)
}

export interface Sector<T> {
  item: T
  start: number
  end: number
}

/** Each item's slice of a turn, in radians, one after another as large as its share of `total`. */
export function sectors<T>(items: T[], value: (item: T) => number, total: number, from = 0): Sector<T>[] {
  const ends = items.reduce<number[]>((all, item) => [...all, (all.at(-1) ?? from) + (value(item) / total) * Math.PI * 2], [])
  return items.map((item, index) => ({ item, start: index ? ends[index - 1] : from, end: ends[index] }))
}
