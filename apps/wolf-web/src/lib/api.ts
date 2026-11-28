import type {
  Command,
  Options,
  Problem,
  Project,
  SessionInfo,
  SessionRequest,
  UsageStatus,
} from '@/contracts.gen'

export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, problem: Problem) {
    super(problem.message)
    this.status = status
    this.code = problem.code
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? undefined : { 'content-type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const text = await response.text()
  const data = text ? JSON.parse(text) : undefined
  if (!response.ok) throw new ApiError(response.status, data as Problem)
  return data as T
}

export const api = {
  projects: () => call<Project[]>('GET', '/projects'),
  options: () => call<Options>('GET', '/options'),
  usage: () => call<UsageStatus>('GET', '/usage'),
  sessions: () => call<SessionInfo[]>('GET', '/sessions'),
  open: (request: SessionRequest) => call<SessionInfo>('POST', '/sessions', request),
  close: (id: string) => call<void>('DELETE', `/sessions/${id}`),
  send: (id: string, command: Command) => call<void>('POST', `/sessions/${id}/commands`, command),
  stream: (id: string, after: number) => {
    const origin = location.origin.replace(/^http/, 'ws')
    return new WebSocket(`${origin}/api/sessions/${id}/stream?after=${after}`)
  },
}
