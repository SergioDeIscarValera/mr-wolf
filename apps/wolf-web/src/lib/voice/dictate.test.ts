import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { dictate, loudness } from '@/lib/voice/dictate'
import { openMicrophone } from '@/lib/voice/microphone'

vi.mock('@/lib/voice/microphone', () => ({ openMicrophone: vi.fn() }))

class Socket {
  static OPEN = 1
  static all: Socket[] = []
  readyState = 0
  sent: unknown[] = []
  onopen?: () => void
  onmessage?: (event: { data: string }) => void
  onclose?: (event: { code: number }) => void
  close = vi.fn()
  constructor() {
    Socket.all.push(this)
  }
  send(what: unknown) {
    this.sent.push(what)
  }
  open() {
    this.readyState = 1
    this.onopen?.()
  }
  drop(code: number) {
    this.readyState = 3
    this.onclose?.({ code })
  }
  says(text: string, done = false) {
    this.onmessage?.({ data: JSON.stringify({ text, done }) })
  }
}

const closeMicrophone = vi.fn()
const sound = (level: number) => new Int16Array(800).fill(level)
let hear: (sound: Int16Array<ArrayBuffer>) => void
let loseMicrophone: () => void

beforeEach(() => {
  vi.useFakeTimers()
  vi.stubGlobal('WebSocket', Socket)
  Socket.all = []
  closeMicrophone.mockClear()
  vi.mocked(openMicrophone).mockImplementation(async (onSound, onLost) => {
    ;[hear, loseMicrophone] = [onSound, onLost]
    return { mute: vi.fn(), close: closeMicrophone }
  })
})
afterEach(() => vi.useRealTimers())

async function speaking() {
  const on = { onOpen: vi.fn(), onLevel: vi.fn(), onText: vi.fn(), onDone: vi.fn(), onFail: vi.fn() }
  const dictation = dictate(on)
  await vi.runAllTimersAsync()
  return { on, dictation }
}

test('what is said before the server answers is sent once it does, and the text comes back', async () => {
  const { on, dictation } = await speaking()
  expect(on.onOpen).toHaveBeenCalled()
  hear(sound(1))
  const [socket] = Socket.all
  socket.open()
  hear(sound(2))
  expect(socket.sent).toEqual([sound(1), sound(2)])
  socket.says('Clean the')
  expect(on.onText).toHaveBeenLastCalledWith('Clean the')

  dictation.finish()
  expect(closeMicrophone).toHaveBeenCalled()
  expect(socket.sent.at(-1)).toBe('')
  expect(on.onDone).not.toHaveBeenCalled()
  socket.says('Clean the car.', true)
  expect(on.onDone).toHaveBeenCalledWith('Clean the car.')
})

test('a link that drops is opened again and hears all that was said, its end too', async () => {
  const { on, dictation } = await speaking()
  Socket.all[0].open()
  hear(sound(1))
  Socket.all[0].drop(1006)
  hear(sound(2))
  dictation.finish()
  await vi.advanceTimersByTimeAsync(500)
  Socket.all[1].open()
  expect(Socket.all[1].sent).toEqual([sound(1), sound(2), ''])
  expect(on.onFail).not.toHaveBeenCalled()
})

test('a server that cannot be reached, or refuses, ends it with the microphone closed', async () => {
  const { on } = await speaking()
  for (let tries = 0; tries < 4; tries++) {
    Socket.all.at(-1)?.drop(1006)
    await vi.advanceTimersByTimeAsync(2000)
  }
  expect(Socket.all).toHaveLength(4)
  expect(on.onFail).toHaveBeenCalledExactlyOnceWith('lost')
  expect(closeMicrophone).toHaveBeenCalled()

  const refused = await speaking()
  Socket.all.at(-1)?.drop(4500)
  expect(refused.on.onFail).toHaveBeenCalledExactlyOnceWith('lost')
})

test.each([
  ['NotAllowedError', 'denied'],
  ['NotFoundError', 'missing'],
])('a microphone that ends in %s is told as %s', async (name, why) => {
  vi.mocked(openMicrophone).mockRejectedValue(new DOMException('', name))
  const { on } = await speaking()
  expect(on.onFail).toHaveBeenCalledExactlyOnceWith(why)
  expect(Socket.all[0].close).toHaveBeenCalled()
})

test('one given up before the microphone opens leaves it closed', async () => {
  dictate({ onOpen: vi.fn(), onLevel: vi.fn(), onText: vi.fn(), onDone: vi.fn(), onFail: vi.fn() }).cancel()
  await vi.runAllTimersAsync()
  expect(closeMicrophone).toHaveBeenCalled()
})

test('a microphone taken away, or forgotten for ten minutes, ends what was being said', async () => {
  await speaking()
  Socket.all[0].open()
  loseMicrophone()
  expect(Socket.all[0].sent).toEqual([''])

  await speaking()
  Socket.all[1].open()
  for (let chunk = 0; chunk < 10 * 60 * 20; chunk++) hear(sound(1))
  expect(Socket.all[1].sent.at(-1)).toBe('')
})

test('nobody speaking is no message', async () => {
  const { on } = await speaking()
  Socket.all[0].says('', true)
  expect(on.onFail).toHaveBeenCalledWith('nothing')
  expect(on.onDone).not.toHaveBeenCalled()
})

test('an empty room is flat and a shout fills the bar', () => {
  expect(loudness(sound(0))).toBe(0)
  expect(loudness(sound(0x7fff))).toBeCloseTo(1)
  expect(loudness(sound(3000))).toBeGreaterThan(loudness(sound(300)))
})
