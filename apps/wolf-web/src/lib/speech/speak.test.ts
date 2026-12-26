import { beforeEach, expect, type MockInstance, test, vi } from 'vitest'
import { api } from '@/lib/api'
import { hush, type Listener, speak } from '@/lib/speech/speak'

class Player extends EventTarget {
  src: string
  ended = false
  playing = false
  currentTime = 0
  duration = 10
  constructor(src: string) {
    super()
    this.src = src
    players.push(this)
  }
  play() {
    this.playing = true
    return Promise.resolve()
  }
  pause() {
    this.playing = false
  }
  end() {
    this.ended = true
    this.dispatchEvent(new Event('ended'))
    this.ended = false
  }
}

let players: Player[]
let on: { [name in keyof Listener]: ReturnType<typeof vi.fn<Listener[name]>> }
let say: MockInstance<typeof api.say>
const asked = () => say.mock.calls.map(([{ text }]) => text)
const playing = async (what: string) => {
  await vi.waitFor(() => expect(players.at(-1)?.src).toBe(`blob:${what}`))
  return players.at(-1)!
}

beforeEach(() => {
  players = []
  vi.stubGlobal('Audio', Player)
  vi.spyOn(URL, 'createObjectURL').mockImplementation((sound) => `blob:${(sound as Blob).type}`)
  vi.spyOn(URL, 'revokeObjectURL').mockReturnValue()
  say = vi.spyOn(api, 'say').mockImplementation(({ text }) => Promise.resolve(new Blob([], { type: text })))
  on = { onPhase: vi.fn(), onProgress: vi.fn(), onEnd: vi.fn(), onFail: vi.fn() }
})

test('each piece follows the one before, and only the next is asked for ahead', async () => {
  speak(['one', 'two', 'three'], 'en', on)
  const player = await playing('one')
  expect(asked()).toEqual(['one', 'two'])
  player.end()
  await playing('two')
  expect(asked()).toEqual(['one', 'two', 'three'])
  player.currentTime = 5
  player.dispatchEvent(new Event('timeupdate'))
  expect(on.onProgress).toHaveBeenLastCalledWith((3 + 1.5) / 11)
  player.end()
  await playing('three')
  expect(on.onEnd).not.toHaveBeenCalled()
  player.end()
  await vi.waitFor(() => expect(on.onEnd).toHaveBeenCalledOnce())
})

test('paused before its sound is there, it waits to be told to go on', async () => {
  const speaking = speak(['one'], 'en', on)
  speaking.toggle()
  const player = await playing('one')
  expect(player.playing).toBe(false)
  expect(on.onPhase).toHaveBeenLastCalledWith('paused')
  speaking.toggle()
  expect(player.playing).toBe(true)
  expect(on.onPhase).toHaveBeenLastCalledWith('playing')
})

test('stopped, it asks for nothing more and is not a failure', async () => {
  speak(['one', 'two', 'three'], 'en', on)
  const player = await playing('one')
  hush()
  await vi.waitFor(() => expect(on.onEnd).toHaveBeenCalledOnce())
  expect(player.playing).toBe(false)
  expect(say.mock.lastCall?.[1]?.aborted).toBe(true)
  expect(asked()).toEqual(['one', 'two'])
  expect(on.onFail).not.toHaveBeenCalled()
})

test('a message that starts quiets the one before', async () => {
  speak(['one'], 'en', on)
  const first = await playing('one')
  speak(['two'], 'en', { ...on, onEnd: vi.fn() })
  await playing('two')
  expect(first.playing).toBe(false)
  expect(on.onEnd).toHaveBeenCalledOnce()
})

test('a piece with nothing to say is passed over', async () => {
  say.mockResolvedValueOnce(undefined)
  speak(['—', 'two'], 'en', on)
  await playing('two')
})

test('a piece that does not come ends it, and says so', async () => {
  say.mockRejectedValue(new Error('no voice'))
  speak(['one', 'two'], 'en', on)
  await vi.waitFor(() => expect(on.onFail).toHaveBeenCalledOnce())
  expect(on.onEnd).not.toHaveBeenCalled()
})
