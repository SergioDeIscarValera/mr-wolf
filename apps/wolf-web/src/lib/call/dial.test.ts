import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { CallOutput } from '@/contracts.gen'
import { dial } from '@/lib/call/dial'
import { takeGreeting } from '@/lib/call/greeting'
import { routes } from '@/lib/call/route'
import { openVoice } from '@/lib/call/voice'
import { openMicrophone } from '@/lib/voice/microphone'

vi.mock('@/lib/voice/microphone', () => ({ openMicrophone: vi.fn() }))
vi.mock('@/lib/call/voice', () => ({ openVoice: vi.fn() }))
vi.mock('@/lib/call/greeting', () => ({ takeGreeting: vi.fn() }))
vi.mock('@/lib/call/route', () => ({ ANY: '', routes: vi.fn() }))

class Socket {
  static OPEN = 1
  static all: Socket[] = []
  readyState = 1
  sent: unknown[] = []
  onmessage?: (event: { data: string | ArrayBuffer }) => void
  onclose?: (event: { code: number }) => void
  close = vi.fn()
  url: string
  constructor(url: string) {
    this.url = url
    Socket.all.push(this)
  }
  send(what: unknown) {
    this.sent.push(typeof what === 'string' ? JSON.parse(what) : what)
  }
  tell(what: CallOutput) {
    this.onmessage?.({ data: JSON.stringify(what) })
  }
  says(piece: number, text: string) {
    this.tell({ type: 'spoken', piece, text })
    const sound = new ArrayBuffer(8)
    new DataView(sound).setUint32(0, piece)
    this.onmessage?.({ data: sound })
  }
  drop(code: number) {
    this.readyState = 3
    this.onclose?.({ code })
  }
}

const GREETING = -1
const RECORDED = { id: 'g1', text: 'I solve problems.', sound: new ArrayBuffer(4) }
const microphone = { mute: vi.fn(), close: vi.fn() }
const waiting = new Set<number>()
const voice = {
  play: vi.fn((piece: number) => void waiting.add(piece)),
  has: (piece: number) => waiting.has(piece),
  duck: vi.fn(),
  hush: vi.fn(() => waiting.clear()),
  reopen: vi.fn(),
  level: () => 0,
  close: vi.fn(),
}
let start: (piece: number) => void
let finish: (piece: number) => void
let hear: (sound: Int16Array<ArrayBuffer>) => void
let lose: () => void
let devices: EventTarget

beforeEach(() => {
  vi.useFakeTimers()
  vi.stubGlobal('WebSocket', Socket)
  devices = new EventTarget()
  vi.stubGlobal('navigator', { language: 'en', mediaDevices: devices })
  localStorage.clear()
  Socket.all = []
  waiting.clear()
  vi.clearAllMocks()
  vi.mocked(openMicrophone).mockImplementation(async (onSound, onLost) => {
    hear = onSound
    lose = onLost
    return microphone
  })
  vi.mocked(routes).mockResolvedValue(undefined)
  vi.mocked(takeGreeting).mockResolvedValue(RECORDED)
  vi.mocked(openVoice).mockImplementation(({ onStart, onPlayed }) => {
    start = onStart
    finish = (piece) => {
      waiting.delete(piece)
      onPlayed(piece)
    }
    return voice
  })
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

async function answered(project: string | null = 'car') {
  const call = dial(project)
  await vi.advanceTimersByTimeAsync(0)
  const [socket] = Socket.all
  start(GREETING)
  finish(GREETING)
  socket.tell({ type: 'opened', call: 'c1' })
  socket.says(0, 'It is clean.')
  start(0)
  return { call, socket }
}

test('he picks up at once with what was recorded, and hears nobody until it is over', async () => {
  const call = dial('the car')
  await vi.advanceTimersByTimeAsync(0)
  const [socket] = Socket.all
  const asked = new URL(socket.url).searchParams
  expect([asked.get('project'), asked.get('greeting')]).toEqual(['the car', 'g1'])
  expect(voice.play).toHaveBeenCalledWith(GREETING, RECORDED.sound)
  expect(call.shown().phase).toBe('calling')
  start(GREETING)
  expect(call.shown()).toMatchObject({ phase: 'open', speaking: true, lines: [{ by: 'wolf', text: 'I solve problems.' }] })
  const sound = new Int16Array(800)
  hear(sound)
  expect(socket.sent).toEqual([])
  finish(GREETING)
  hear(sound)
  expect(socket.sent).toEqual([sound])
})

test('with no recording at hand he picks up in silence, and listens', async () => {
  vi.mocked(takeGreeting).mockRejectedValue(new Error('no voice'))
  const call = dial('car')
  await vi.advanceTimersByTimeAsync(0)
  expect(call.shown().phase).toBe('open')
  hear(new Int16Array(800))
  expect(Socket.all[0].sent).toHaveLength(1)
})

test('each piece that was heard is told to the server', async () => {
  const { call, socket } = await answered()
  finish(0)
  expect(socket.sent).toEqual([{ type: 'played', piece: 0 }])
  expect(call.shown().speaking).toBe(false)
})

test('calling nobody in particular names no project', async () => {
  const { socket } = await answered(null)
  expect(new URL(socket.url).searchParams.has('project')).toBe(false)
})

test('a link that drops takes the same call up again, and nothing is heard twice', async () => {
  const { call, socket } = await answered()
  socket.says(1, 'The car is clean.')
  socket.drop(1006)
  finish(0)
  expect(call.shown().phase).toBe('away')
  await vi.advanceTimersByTimeAsync(1000)
  const again = Socket.all[1]
  expect(new URL(again.url).searchParams.get('held')).toBe('c1')
  again.tell({ type: 'opened', call: 'c1' })
  expect(call.shown().phase).toBe('open')
  again.says(0, 'It is clean.')
  again.says(1, 'The car is clean.')
  // The greeting and the two pieces.
  expect(voice.play).toHaveBeenCalledTimes(3)
  // It was heard while nobody could be told, and the other one is still to be.
  expect(again.sent).toEqual([{ type: 'played', piece: 0 }])
})

test('a call nobody could take up again in a minute is lost', async () => {
  const { call, socket } = await answered()
  socket.drop(1006)
  for (let tries = 1; call.shown().phase !== 'over' && tries < 100; tries++) {
    await vi.advanceTimersByTimeAsync(1000)
    Socket.all.at(-1)?.drop(1006)
  }
  expect(call.shown().ended).toBe('lost')
  expect(Date.now()).toBeGreaterThan(60_000)
  expect(microphone.close).toHaveBeenCalled()
})

test.each([
  [4410, 'lost'],
  [4500, 'failed'],
] as const)('a server that closes with %i ends it as %s', async (code, ended) => {
  const { call, socket } = await answered()
  socket.drop(code)
  expect(call.shown()).toMatchObject({ phase: 'over', ended })
  await vi.runAllTimersAsync()
  expect(Socket.all).toHaveLength(1)
})

test('hanging up says so, and closes the microphone and the voice', async () => {
  const { call, socket } = await answered()
  call.hangUp()
  expect(socket.sent.at(-1)).toEqual({ type: 'hang.up' })
  expect(call.shown().ended).toBe('said')
  expect(microphone.close).toHaveBeenCalledOnce()
  expect(voice.close).toHaveBeenCalledOnce()
  expect(socket.close).toHaveBeenCalled()
})

test('hung up while the browser still asks for the microphone, it calls nobody', async () => {
  let given: (opened: typeof microphone) => void = () => {}
  vi.mocked(openMicrophone).mockReturnValue(new Promise((give) => (given = give)))
  const call = dial('car')
  await vi.advanceTimersByTimeAsync(0)
  call.hangUp()
  given(microphone)
  await vi.advanceTimersByTimeAsync(0)
  expect(Socket.all).toHaveLength(0)
  expect(microphone.close).toHaveBeenCalledOnce()
})

test('a microphone that was denied is said, and nobody is called', async () => {
  vi.mocked(openMicrophone).mockRejectedValue(new DOMException('', 'NotAllowedError'))
  const call = dial('car')
  await vi.advanceTimersByTimeAsync(0)
  expect(call.shown().ended).toBe('denied')
  expect(Socket.all).toHaveLength(0)
})

test('somebody who speaks over him lowers his voice, and breaking in ends what he was saying', async () => {
  const { call, socket } = await answered()
  socket.tell({ type: 'ducked', low: true })
  expect(voice.duck).toHaveBeenCalledWith(true)
  socket.tell({ type: 'hushed' })
  expect(voice.hush).toHaveBeenCalled()
  expect(call.shown().speaking).toBe(false)
})

test('the sound of the person goes up, and how loud it is is told until they mute it', async () => {
  const { call, socket } = await answered()
  const loud = new Int16Array(800).fill(0x7fff)
  call.level.current = vi.fn()
  hear(loud)
  expect(socket.sent.at(-1)).toBe(loud)
  expect(vi.mocked(call.level.current).mock.lastCall?.[0]).toBeGreaterThan(0.9)
  call.mute(true)
  expect(microphone.mute).toHaveBeenLastCalledWith(true)
  hear(loud)
  expect(call.level.current).toHaveBeenLastCalledWith(0)
})

const PHONE = { loud: 'speaker', quiet: 'ear' }
const settled = () => vi.advanceTimersByTimeAsync(0)
const asked = () => vi.mocked(openMicrophone).mock.calls.map(([, , device]) => device)

test('where a page cannot choose, one microphone is opened and no loudspeaker is offered', async () => {
  const { call } = await answered()
  expect(asked()).toEqual([''])
  expect(call.shown().loud).toBeUndefined()
})

test('the loudspeaker is taken in the middle of a call, muted as it was, and the next call remembers', async () => {
  vi.mocked(routes).mockResolvedValue(PHONE)
  const { call } = await answered()
  expect(asked()).toEqual(['ear'])
  expect(call.shown().loud).toBe(false)
  call.mute(true)
  microphone.mute.mockClear()
  call.speakLoud(true)
  await settled()
  expect(asked()).toEqual(['ear', 'speaker'])
  expect(call.shown().loud).toBe(true)
  expect(microphone.mute).toHaveBeenCalledWith(true)
  expect(voice.reopen).toHaveBeenCalledOnce()
  // With none open a phone takes the call for over.
  expect(microphone.close.mock.invocationCallOrder[0]).toBeGreaterThan(
    vi.mocked(openMicrophone).mock.invocationCallOrder[1],
  )
  call.hangUp()
  dial('car')
  await settled()
  expect(asked().at(-1)).toBe('speaker')
})

test('the first call learns the names once it is given a microphone', async () => {
  vi.mocked(routes).mockResolvedValueOnce(undefined).mockResolvedValue(PHONE)
  const { call } = await answered()
  expect(asked()).toEqual(['', 'ear'])
  expect(call.shown().loud).toBe(false)
  expect(openVoice).toHaveBeenCalledOnce()
})

test('two presses in a row end where the last one said', async () => {
  vi.mocked(routes).mockResolvedValue(PHONE)
  const { call } = await answered()
  call.speakLoud(true)
  call.speakLoud(false)
  await settled()
  expect(call.shown().loud).toBe(false)
  expect(asked().at(-1)).toBe('ear')
})

test('a headset goes in and out, and the call goes on', async () => {
  vi.mocked(routes).mockResolvedValue(PHONE)
  const { call } = await answered()
  vi.mocked(routes).mockResolvedValue({ ...PHONE, quiet: 'default' })
  devices.dispatchEvent(new Event('devicechange'))
  await settled()
  expect(asked().at(-1)).toBe('default')
  vi.mocked(routes).mockResolvedValue(PHONE)
  lose()
  await settled()
  expect(asked().at(-1)).toBe('ear')
  expect(call.shown().phase).toBe('open')
})

test('a loudspeaker that cannot be taken leaves the call as it was', async () => {
  vi.mocked(routes).mockResolvedValue(PHONE)
  const { call } = await answered()
  vi.mocked(openMicrophone).mockRejectedValueOnce(new DOMException('', 'NotReadableError'))
  call.speakLoud(true)
  await settled()
  expect(call.shown()).toMatchObject({ phase: 'open', loud: false })
  expect(microphone.close).not.toHaveBeenCalled()
})

test('a microphone that is gone, with no other to take, ends the call', async () => {
  const { call } = await answered()
  vi.mocked(openMicrophone).mockRejectedValue(new DOMException('', 'NotFoundError'))
  lose()
  await settled()
  expect(call.shown().ended).toBe('missing')
})
