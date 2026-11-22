import type {
  Frame,
  PermissionRequest,
  ToolCall,
  ToolResult,
  TurnFinished,
} from '@/contracts.gen'

export type Item =
  | { kind: 'prompt' | 'text'; seq: number; text: string }
  | { kind: 'tool'; seq: number; call: ToolCall; result?: ToolResult }
  | { kind: 'permission'; seq: number; request: PermissionRequest; open: boolean }
  | { kind: 'end'; seq: number; outcome: TurnFinished['outcome']; detail: string | null }

export interface Transcript {
  items: Item[]
  busy: boolean
  model?: string
}

/** What a reader sees: results folded into their calls, and only the turns that went wrong. */
export function transcript(frames: Frame[]): Transcript {
  const items: Item[] = []
  const tools = new Map<string, Extract<Item, { kind: 'tool' }>>()
  let busy = false
  let model: string | undefined

  for (const { seq, event } of frames) {
    switch (event.type) {
      case 'session.started':
        model = event.model
        break
      case 'prompt':
        busy = true
        items.push({ kind: 'prompt', seq, text: event.text })
        break
      case 'text':
        items.push({ kind: 'text', seq, text: event.text })
        break
      case 'tool.call': {
        const item = { kind: 'tool' as const, seq, call: event }
        tools.set(event.call_id, item)
        items.push(item)
        break
      }
      case 'tool.result': {
        const item = tools.get(event.call_id)
        if (item) item.result = event
        break
      }
      case 'permission.request':
        items.push({ kind: 'permission', seq, request: event, open: true })
        break
      case 'turn.finished':
        busy = false
        // Nothing waits for an answer once its turn is over.
        for (const item of items) if (item.kind === 'permission') item.open = false
        if (event.outcome !== 'completed')
          items.push({ kind: 'end', seq, outcome: event.outcome, detail: event.detail ?? null })
        break
    }
  }
  return { items, busy, model }
}
