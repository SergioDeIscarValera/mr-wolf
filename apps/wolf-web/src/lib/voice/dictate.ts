import type { Transcript } from '@/contracts.gen'
import { api } from '@/lib/api'
import { type Microphone, openMicrophone } from './microphone'
import { RATE } from './resample'

export type Failure = 'denied' | 'missing' | 'lost' | 'nothing'

export interface Listener {
  onOpen: () => void
  /** How loud it is now, from 0 to 1. */
  onLevel: (level: number) => void
  onText: (text: string) => void
  onDone: (text: string) => void
  onFail: (why: Failure) => void
}

export interface Dictation {
  /** The person is done: the last of the text is on its way. */
  finish: () => void
  /** Forgets what was said. */
  cancel: () => void
}

/** A microphone somebody forgot open is closed after this long, with what it heard. */
const LONGEST = 10 * 60 * RATE
const TRIES = 3
const AGAIN_AFTER = 500
/** A close from here on is an answer of the server, not a link that dropped. */
const REFUSED = 4000
const FULL_SCALE = 0x8000
const QUIETEST = -50

/** Loudness as an ear tells it: 0 for an empty room, 1 for a shout into the microphone. */
export function loudness(sound: Int16Array | Float32Array, full = FULL_SCALE): number {
  let power = 0
  for (const sample of sound) power += (sample / full) ** 2 / sound.length
  return Math.max(0, 1 - (10 * Math.log10(power)) / QUIETEST)
}

/**
 * Sends what the microphone hears and tells its text as it comes. All that was said is kept until
 * the end: a link that drops is opened again and hears it whole, so no word goes with it.
 */
export function dictate(on: Listener): Dictation {
  const said: Int16Array<ArrayBuffer>[] = []
  let length = 0
  let socket: WebSocket | undefined
  let microphone: Microphone | undefined
  let tries = 0
  let finished = false
  let ended = false

  const hang = () => {
    ended = true
    microphone?.close()
    socket?.close()
  }
  const fail = (why: Failure) => {
    if (ended) return
    hang()
    on.onFail(why)
  }
  const send = (what: Int16Array<ArrayBuffer> | string) => {
    if (socket?.readyState === WebSocket.OPEN) socket.send(what)
  }
  const finish = () => {
    if (finished) return
    finished = true
    microphone?.close()
    send('')
  }

  const connect = () => {
    if (ended) return
    socket = api.dictation()
    socket.onopen = () => {
      said.forEach(send)
      if (finished) send('')
    }
    socket.onmessage = ({ data }: MessageEvent<string>) => {
      if (ended) return
      const { text, done } = JSON.parse(data) as Transcript
      if (!done) return on.onText(text)
      if (!text) return fail('nothing')
      hang()
      on.onDone(text)
    }
    socket.onclose = ({ code }) => {
      if (ended) return
      if (code >= REFUSED || ++tries > TRIES) fail('lost')
      else setTimeout(connect, AGAIN_AFTER * tries)
    }
  }

  connect()
  openMicrophone((sound) => {
    said.push(sound)
    length += sound.length
    send(sound)
    on.onLevel(loudness(sound))
    if (length >= LONGEST) finish()
  }, finish).then(
    (opened) => {
      microphone = opened
      if (ended || finished) opened.close()
      else on.onOpen()
    },
    (error: Error) => fail(error.name === 'NotAllowedError' ? 'denied' : 'missing'),
  )
  return { finish, cancel: hang }
}
