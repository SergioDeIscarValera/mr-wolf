import type {
  Frame,
  Media,
  PermissionRequest,
  QuestionRequest,
  ToolCall,
  ToolResult,
  TurnFinished,
} from '@/contracts.gen'

export type Item =
  /** `sender` names the session that says it, or the job when `job` is set; empty, the person. */
  | { kind: 'prompt'; seq: number; text: string; media: Media[]; sender: string; job?: boolean }
  | { kind: 'text'; seq: number; text: string }
  /** Files the agent handed over on purpose. */
  | { kind: 'media'; seq: number; media: Media[]; note: string }
  /** A command the agent hands the person, for their terminal. */
  | { kind: 'command'; seq: number; command: string; note: string }
  | { kind: 'tool'; seq: number; call: ToolCall; result?: ToolResult }
  | { kind: 'permission'; seq: number; request: PermissionRequest; open: boolean }
  | {
      kind: 'question'
      seq: number
      request: QuestionRequest
      answers?: Record<string, string>
      open: boolean
    }
  | { kind: 'end'; seq: number; outcome: TurnFinished['outcome']; detail: string | null }

export interface Transcript {
  items: Item[]
  busy: boolean
  model?: string
  /** The `seq` of the last frame taken in. */
  last: number
}

export const EMPTY: Transcript = { items: [], busy: false, last: 0 }

/**
 * What a reader sees after more frames: results folded into their calls, and only the turns
 * that went wrong. An item that did not change stays the same object, so nothing redraws it.
 */
export function add(seen: Transcript, frames: Frame[]): Transcript {
  if (frames.length === 0) return seen
  const items = [...seen.items]
  let { busy, model } = seen

  for (const { seq, event } of frames) {
    switch (event.type) {
      case 'session.started':
        model = event.model
        break
      case 'prompt':
        busy = true
        items.push({
          kind: 'prompt',
          seq,
          text: event.text,
          media: event.media ?? [],
          sender: event.sender ?? '',
          ...(event.job ? { job: true } : {}),
        })
        break
      case 'text':
        // It also works with nobody asking, when a task it left running comes back.
        busy = true
        items.push({ kind: 'text', seq, text: event.text })
        break
      case 'media':
        items.push({ kind: 'media', seq, media: event.media, note: event.note ?? '' })
        break
      case 'command.suggested':
        items.push({ kind: 'command', seq, command: event.command, note: event.note ?? '' })
        break
      case 'tool.call':
        busy = true
        items.push({ kind: 'tool', seq, call: event })
        break
      case 'tool.result':
        // A result follows its call closely: look from the end.
        for (let index = items.length - 1; index >= 0; index--) {
          const item = items[index]
          if (item.kind === 'tool' && item.call.call_id === event.call_id) {
            items[index] = { ...item, result: event }
            break
          }
        }
        break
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
        // Nothing waits for an answer once its turn is over.
        items.forEach((item, index) => {
          if ((item.kind === 'permission' || item.kind === 'question') && item.open)
            items[index] = { ...item, open: false }
        })
        if (event.outcome !== 'completed')
          items.push({ kind: 'end', seq, outcome: event.outcome, detail: event.detail ?? null })
        break
    }
  }
  return { items, busy, model, last: frames[frames.length - 1].seq }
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
