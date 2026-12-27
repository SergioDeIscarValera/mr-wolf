import type {
  ContextReported,
  Frame,
  Media,
  PermissionRequest,
  QuestionRequest,
  ToolCall,
  TaskFinished,
  TaskStarted,
  ToolResult,
  TurnFinished,
} from '@/contracts.gen'

/**
 * `sender` names the session that says it, or the job when `job` is set; empty, the person, or
 * the service itself, back from a restart, when `restart` is set.
 * `id` is what the session calls it; `dropped` marks one the agent stopped before taking in.
 */
export interface Said {
  kind: 'prompt'
  seq: number
  text: string
  media: Media[]
  sender: string
  job?: boolean
  restart?: boolean
  id?: string
  /** Who said it, by id, when a person did. */
  author?: string
  dropped?: boolean
}

/** A tool call, and its result once it is back. */
export interface Work {
  kind: 'tool'
  seq: number
  call: ToolCall
  result?: ToolResult
  /** The frames the stream cut short, by their `seq`: where the rest of it is read. */
  cut?: number[]
}

export type Item =
  | Said
  | { kind: 'text'; seq: number; text: string }
  /** Files the agent handed over on purpose. */
  | { kind: 'media'; seq: number; media: Media[]; note: string }
  /** A command the agent hands the person, for their terminal. */
  | { kind: 'command'; seq: number; command: string; note: string }
  | Work
  | { kind: 'permission'; seq: number; request: PermissionRequest; open: boolean }
  | {
      kind: 'question'
      seq: number
      request: QuestionRequest
      answers?: Record<string, string>
      open: boolean
    }
  | { kind: 'end'; seq: number; outcome: TurnFinished['outcome']; detail: string | null }

/** How full a context is, against where it is compacted. */
export type Gauge = Pick<ContextReported, 'used' | 'limit' | 'model'>

/** Work the agent set going beside its turn, as it is now. Times in seconds since 1970. */
export interface Task extends Pick<TaskStarted, 'kind' | 'description'> {
  id: string
  /** The call that set it going, which all a sub-agent says names. */
  call?: string
  agent: string
  started?: number
  ended?: number
  outcome?: TaskFinished['outcome']
  activity: string
  tokens: number
  tools: number
  summary: string
}

export interface Transcript {
  /** What the agent itself said and did. */
  items: Item[]
  /** What was said during the work and waits for the agent to take it in, oldest first. */
  queue: Said[]
  /** The prompts that start each version of the conversation from one point, by each of them. */
  versions: Record<string, string[]>
  /** What each version left aside says, by the prompt it starts with. */
  aside: Record<string, Item[]>
  /** The prompt said again, whose versions the next prompt joins. */
  again?: string
  /** What each sub-agent said and did, by the call that set it going. */
  inner: Record<string, Item[]>
  tasks: Task[]
  context?: Gauge
  /** The context of each sub-agent, by the call that set it going. */
  gauges: Record<string, Gauge>
  busy: boolean
  /** When the agent began the work it is still on, in seconds since 1970: unknown in old ones. */
  since?: number
  model?: string
  /** The `seq` of the last frame taken in. */
  last: number
}

export const EMPTY: Transcript = {
  items: [],
  queue: [],
  versions: {},
  aside: {},
  inner: {},
  tasks: [],
  gauges: {},
  busy: false,
  last: 0,
}

/** Folds a result into its call, which it follows closely: looked for from the end. */
function fold(items: Item[], result: ToolResult, cut?: number) {
  for (let index = items.length - 1; index >= 0; index--) {
    const item = items[index]
    if (item.kind === 'tool' && item.call.call_id === result.call_id) {
      items[index] = { ...item, result, ...(cut !== undefined && { cut: [...(item.cut ?? []), cut] }) }
      return
    }
  }
}

/**
 * What a reader sees after more frames: results folded into their calls, and only the turns
 * that went wrong. An item that did not change stays the same object, so nothing redraws it.
 */
export function add(seen: Transcript, frames: Frame[]): Transcript {
  if (frames.length === 0) return seen
  const items = [...seen.items]
  let { queue, versions, aside, again } = seen
  // Moves what waited into what was said, as it is taken in or dropped.
  const settle = (ids: string[], change: Partial<Said> = {}) => {
    const settled = queue.filter((said) => said.id !== undefined && ids.includes(said.id))
    if (settled.length === 0) return
    queue = queue.filter((said) => !settled.includes(said))
    items.push(...settled.map((said) => ({ ...said, ...change })))
  }
  // What these frames left as it was stays the same object, for whoever draws only changes.
  const tasks = [...seen.tasks]
  let tasked = false
  let { busy, since, model, context, gauges } = seen
  // Each list of a sub-agent is copied once, on its first change in these frames.
  const inner = { ...seen.inner }
  const copied = new Set<string>()
  const said = (parent?: string | null) => {
    if (!parent) return items
    if (!copied.has(parent)) inner[parent] = [...(inner[parent] ?? [])]
    copied.add(parent)
    return inner[parent]
  }
  const change = (id: string, update: (task: Task) => Partial<Task>) => {
    const index = tasks.findIndex((task) => task.id === id)
    if (index < 0) return
    tasks[index] = { ...tasks[index], ...update(tasks[index]) }
    tasked = true
  }

  for (const { seq, event, at, cut } of frames) {
    const work = () => {
      if (!busy) since = at ?? undefined
      busy = true
    }
    switch (event.type) {
      case 'session.started':
        model = event.model
        // Another engine: what the last one had running ended with it, told or not.
        tasks.forEach((task, index) => {
          if (task.outcome) return
          tasks[index] = { ...task, outcome: 'stopped', ended: at ?? undefined }
          tasked = true
        })
        break
      case 'prompt': {
        const said: Said = {
          kind: 'prompt',
          seq,
          text: event.text,
          media: event.media ?? [],
          sender: event.sender ?? '',
          ...(event.job ? { job: true } : {}),
          ...(event.restart ? { restart: true } : {}),
          ...(event.author ? { author: event.author } : {}),
        }
        if (event.id) said.id = event.id
        if (event.queued) {
          queue = [...queue, said]
          break
        }
        work()
        items.push(said)
        if (again && event.id) {
          const joined = [...(versions[again] ?? [again]), event.id]
          versions = { ...versions, ...Object.fromEntries(joined.map((id) => [id, joined])) }
          again = undefined
        }
        break
      }
      case 'rewound': {
        const at = items.findIndex((item) => item.kind === 'prompt' && item.id === event.prompt_id)
        if (at < 0) break
        aside = { ...aside, [event.prompt_id]: items.splice(at) }
        if (event.restored) items.push(...(aside[event.restored] ?? []))
        else again = event.prompt_id
        break
      }
      case 'prompt.taken':
        work()
        settle([event.prompt_id])
        break
      case 'text':
        // It also works with nobody asking, when a task it left running comes back.
        if (!event.parent) work()
        said(event.parent).push({ kind: 'text', seq, text: event.text })
        break
      case 'media':
        items.push({ kind: 'media', seq, media: event.media, note: event.note ?? '' })
        break
      case 'command.suggested':
        items.push({ kind: 'command', seq, command: event.command, note: event.note ?? '' })
        break
      case 'tool.call':
        if (!event.parent) work()
        said(event.parent).push({ kind: 'tool', seq, call: event, ...(cut && { cut: [seq] }) })
        break
      case 'tool.result':
        fold(said(event.parent), event, cut ? seq : undefined)
        break
      case 'task.started':
        tasked = true
        tasks.push({
          id: event.task_id,
          call: event.call_id ?? undefined,
          kind: event.kind,
          description: event.description,
          agent: event.agent ?? '',
          started: at ?? undefined,
          activity: '',
          tokens: 0,
          tools: 0,
          summary: '',
        })
        break
      case 'task.progress':
        change(event.task_id, () => ({
          activity: event.activity ?? '',
          tokens: event.tokens ?? 0,
          tools: event.tools ?? 0,
        }))
        break
      case 'task.finished':
        // The CLI may tell the same end twice: first when it happens, then with what it found.
        change(event.task_id, (task) => ({
          ended: task.ended ?? at ?? undefined,
          outcome: task.outcome ?? event.outcome,
          summary: task.summary || (event.summary ?? ''),
        }))
        break
      case 'context': {
        const gauge = { used: event.used, limit: event.limit, model: event.model }
        if (event.parent) gauges = { ...gauges, [event.parent]: gauge }
        else context = gauge
        break
      }
      case 'permission.request':
        items.push({ kind: 'permission', seq, request: event, open: true })
        break
      case 'question.request':
        items.push({ kind: 'question', seq, request: event, open: true })
        break
      case 'question.answer':
        for (let index = items.length - 1; index >= 0; index--) {
          const item = items[index]
          if (item.kind === 'question' && item.request.request_id === event.request_id) {
            items[index] = { ...item, answers: event.answers, open: false }
            break
          }
        }
        break
      case 'turn.finished':
        busy = false
        since = undefined
        // Nothing waits for an answer once its turn is over.
        items.forEach((item, index) => {
          if ((item.kind === 'permission' || item.kind === 'question') && item.open)
            items[index] = { ...item, open: false }
        })
        settle(event.dropped ?? [], { dropped: true })
        if (event.outcome !== 'completed')
          items.push({ kind: 'end', seq, outcome: event.outcome, detail: event.detail ?? null })
        break
    }
  }
  return {
    items,
    queue,
    versions,
    aside,
    again,
    inner: copied.size > 0 ? inner : seen.inner,
    tasks: tasked ? tasks : seen.tasks,
    context,
    gauges,
    busy,
    since,
    model,
    last: frames[frames.length - 1].seq,
  }
}

export const transcript = (frames: Frame[]): Transcript => add(EMPTY, frames)

/** Whether the turn in course, or the last one, touched the browser: after the last prompt. */
export const browsing = (items: Item[]): boolean => {
  for (let index = items.length - 1; index >= 0; index--) {
    const item = items[index]
    if (item.kind === 'prompt') return false
    if (item.kind === 'tool' && item.call.tool.startsWith('mcp__claude-in-chrome__')) return true
  }
  return false
}
