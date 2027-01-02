import type {
  Access,
  Analytics,
  BrowserStatus,
  Device,
  Entry,
  Invitation,
  Job,
  JobChange,
  Language,
  Joining,
  Media,
  Command,
  DeploymentSettings,
  Frame,
  GitHubAccount,
  Greeting,
  Options,
  Person,
  PersonChange,
  Problem,
  Project,
  ProjectChange,
  PushKey,
  RewindRequest,
  SessionChange,
  SessionInfo,
  SessionRequest,
  SettingsChange,
  Shared,
  Speech,
  UsageStatus,
  VersionRequest,
} from '@/contracts.gen'
import { said } from '@/lib/i18n'

/** Fired on `window` when the API says the caller is not logged in, or no longer. */
export const UNAUTHENTICATED = 'wolf:unauthenticated'

export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, problem: Problem) {
    super(problem.message)
    this.status = status
    this.code = problem.code
  }
}

/** Where this browser keeps what it is to be told, and the name the server knows it by. */
export const DEVICE = 'wolf.notices'

function device(): Record<string, string> {
  try {
    const { id } = JSON.parse(localStorage.getItem(DEVICE) ?? '{}') as { id?: string }
    return id ? { 'x-wolf-device': id } : {}
  } catch {
    return {}
  }
}

async function ask(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<Response> {
  // A file goes as it is, under its own type; anything else as JSON.
  const file = body instanceof Blob
  const type = file ? body.type || 'application/octet-stream' : 'application/json'
  const response = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? undefined : { 'content-type': type, ...device() },
    body: body === undefined ? undefined : file ? body : JSON.stringify(body),
    signal,
  })
  if (!response.ok) {
    const problem = (await response.json()) as Problem
    if (problem.code === 'unauthenticated') window.dispatchEvent(new Event(UNAUTHENTICATED))
    // A problem this screen knows is said in its language; any other, in the server's words.
    throw new ApiError(response.status, {
      ...problem,
      message: said(`problem.${problem.code}`) ?? problem.message,
    })
  }
  return response
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const text = await (await ask(method, path, body)).text()
  return (text ? JSON.parse(text) : undefined) as T
}

export const api = {
  access: () => call<Access>('GET', '/access'),
  login: (password: string, email = '') => call<Access>('POST', '/login', { email, password }),
  logout: () => call<void>('POST', '/logout'),
  invited: (token: string) => call<Person>('POST', '/invitation', { token }),
  join: (joining: Joining) => call<Access>('POST', '/join', joining),
  people: () => call<Person[]>('GET', '/people'),
  invite: (email: string) => call<Invitation>('POST', '/people', { email }),
  readmit: (person: string) => call<Invitation>('POST', `/people/${person}/invitation`),
  removePerson: (person: string) => call<void>('DELETE', `/people/${person}`),
  changeMe: (change: PersonChange) => call<Person>('PATCH', '/me', change),
  github: () => call<GitHubAccount>('GET', '/me/github'),
  connectGitHub: () => call<GitHubAccount>('POST', '/me/github'),
  disconnectGitHub: () => call<void>('DELETE', '/me/github'),
  logins: () => call<Entry[]>('GET', '/me/logins'),
  closeLogin: (entry: string) => call<void>('DELETE', `/me/logins/${entry}`),
  projects: () => call<Project[]>('GET', '/projects'),
  createProject: (name: string) => call<Project>('POST', '/projects', { name }),
  changeProject: (name: string, change: ProjectChange) =>
    call<Project>('PATCH', `/projects/${encodeURIComponent(name)}`, change),
  deleteProject: (name: string) => call<void>('DELETE', `/projects/${encodeURIComponent(name)}`),
  share: (project: string, email: string) =>
    call<Shared>('POST', `/projects/${encodeURIComponent(project)}/members`, { email }),
  unshare: (project: string, person: string) =>
    call<void>('DELETE', `/projects/${encodeURIComponent(project)}/members/${person}`),
  giveProject: (project: string, person: string) =>
    call<Project>('PUT', `/projects/${encodeURIComponent(project)}/owner/${person}`),
  options: () => call<Options>('GET', '/options'),
  settings: () => call<DeploymentSettings>('GET', '/settings'),
  changeSettings: (change: SettingsChange) => call<DeploymentSettings>('PATCH', '/settings', change),
  resetSettings: () => call<DeploymentSettings>('DELETE', '/settings'),
  usage: () => call<UsageStatus>('GET', '/usage'),
  browserStatus: () => call<BrowserStatus>('GET', '/browser/status'),
  analytics: () => call<Analytics>('GET', '/analytics'),
  jobs: () => call<Job[]>('GET', '/jobs'),
  changeJob: (id: string, change: JobChange) => call<Job>('PATCH', `/jobs/${id}`, change),
  deleteJob: (id: string) => call<void>('DELETE', `/jobs/${id}`),
  sessions: () => call<SessionInfo[]>('GET', '/sessions'),
  open: (request: SessionRequest) => call<SessionInfo>('POST', '/sessions', request),
  change: (id: string, change: SessionChange) =>
    call<SessionInfo>('PATCH', `/sessions/${id}`, change),
  close: (id: string) => call<void>('DELETE', `/sessions/${id}`),
  /** Closes a session as the page goes away: the browser sends it with nobody left to hear the answer. */
  leave: (id: string) => void fetch(`/api/sessions/${id}`, { method: 'DELETE', keepalive: true }),
  send: (id: string, command: Command) => call<void>('POST', `/sessions/${id}/commands`, command),
  /** Says a person is writing to the session, so its engine is up for the prompt. */
  wake: (id: string) => call<void>('POST', `/sessions/${id}/wake`),
  rewind: (id: string, request: RewindRequest) => call<void>('POST', `/sessions/${id}/rewind`, request),
  version: (id: string, request: VersionRequest) => call<void>('POST', `/sessions/${id}/version`, request),
  attach: (id: string, file: File) =>
    call<Media>('POST', `/sessions/${id}/media?name=${encodeURIComponent(file.name)}`, file),
  /** Where the bytes of a media of a session are: an address an image or a link can point at. */
  media: (id: string, media: string) => `/api/sessions/${id}/media/${media}`,
  /** The browser of the server: its state as text, its picture as bytes, and a hand on it. */
  browser: () => {
    const socket = new WebSocket(`${location.origin.replace(/^http/, 'ws')}/api/browser`)
    socket.binaryType = 'blob'
    return socket
  },
  /** The terminal of a session: what its shell says as bytes, and a hand on it. */
  terminal: (id: string) => {
    const socket = new WebSocket(`${location.origin.replace(/^http/, 'ws')}/api/sessions/${id}/terminal`)
    socket.binaryType = 'arraybuffer'
    return socket
  },
  /** The voice of the person as bytes, and its text as it is heard. */
  dictation: () => new WebSocket(`${location.origin.replace(/^http/, 'ws')}/api/dictation`),
  /** What he may pick up a call with, and the recording of one, which the browser keeps. */
  greetings: (language: Language) => call<Greeting[]>('GET', `/call/greetings?language=${language}`),
  greeting: async (id: string) => (await ask('GET', `/call/greetings/${id}`)).arrayBuffer(),
  /** A call to a project, or to Mr. Wolf himself: both voices, and what is made of them. */
  call: (project: string | null, language: Language, about: { greeting: string } | { held: string }) => {
    const asked = new URLSearchParams({ language, ...(project !== null && { project }), ...about })
    const socket = new WebSocket(`${location.origin.replace(/^http/, 'ws')}/api/call?${asked}`)
    socket.binaryType = 'arraybuffer'
    return socket
  },
  /** The sound of a piece of a message; none when there is nothing in it to say. */
  say: async (speech: Speech, signal?: AbortSignal) => {
    const response = await ask('POST', '/speech', speech, signal)
    return response.status === 204 ? undefined : response.blob()
  },
  pushKey: () => call<PushKey>('GET', '/push/key'),
  putDevice: (id: string, wanted: Device) => call<void>('PUT', `/push/devices/${id}`, wanted),
  dropDevice: (id: string) => call<void>('DELETE', `/push/devices/${id}`),
  /** The machine as it is now, a reading every so many seconds, while it is open. */
  machine: (every = 1) => new WebSocket(`${location.origin.replace(/^http/, 'ws')}/api/machine?every=${every}`),
  /** Ends what a session runs while it does not work, or what a closed one left behind. */
  endProcesses: (session: string) => call<void>('DELETE', `/machine/sessions/${encodeURIComponent(session)}/processes`),
  /** Says which list changed, each time one does. */
  changes: () => new WebSocket(`${location.origin.replace(/^http/, 'ws')}/api/changes`),
  /** The last thing said in each session, and then in each that says another. */
  said: () => new WebSocket(`${location.origin.replace(/^http/, 'ws')}/api/said`),
  stream: (id: string, after: number) => {
    const origin = location.origin.replace(/^http/, 'ws')
    return new WebSocket(`${origin}/api/sessions/${id}/stream?after=${after}&batch=true&brief=true`)
  },
  /** One frame of a transcript with all it said, where the stream cut it short. */
  frame: (id: string, seq: number) => call<Frame>('GET', `/sessions/${id}/frames/${seq}`),
}
