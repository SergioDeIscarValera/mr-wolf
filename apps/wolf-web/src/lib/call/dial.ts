import type { CallEnded, CallInput, CallOutput } from '@/contracts.gen'
import { keep, kept } from '@/hooks/useKept'
import { api } from '@/lib/api'
import { language } from '@/lib/i18n'
import { hush } from '@/lib/speech/speak'
import { loudness } from '@/lib/voice/dictate'
import { type Microphone, openMicrophone } from '@/lib/voice/microphone'
import { follow, say, SILENCE, type Talk } from './talk'
import { takeGreeting } from './greeting'
import { ANY, routes } from './route'
import { openVoice, type Voice } from './voice'

export type End = CallEnded['why'] | 'denied' | 'missing' | 'lost'

export interface Shown extends Talk {
  /** `away` while the link is down and the call waits for it. */
  phase: 'calling' | 'open' | 'away' | 'over'
  /** When it was answered, in seconds since 1970, and when it was over. */
  since?: number
  until?: number
  ended?: End
  muted: boolean
  /** Whether it sounds through the loudspeaker; left out where that is not for the page to say. */
  loud?: boolean
}

export interface Call {
  /** The project called; none when it is Mr. Wolf himself. */
  project: string | null
  shown: () => Shown
  subscribe: (told: () => void) => () => void
  /** Told how loud it is, whoever speaks, from 0 to 1. */
  level: { current: ((level: number) => void) | undefined }
  mute: (muted: boolean) => void
  speakLoud: (loud: boolean) => void
  hangUp: () => void
}

const AGAIN_AFTER = 1000
/** The server holds a call for as long, and then it is over. */
const HELD = 60_000
/** A close from here on is an answer of the server, not a link that dropped. */
const REFUSED = 4000
const OVER = 4410
/** The number of a piece goes before its sound. */
const NUMBER = 4
/** What he picks up with is played from here: the server counts its own pieces from 0. */
const GREETING = -1

const LOUD = 'wolf.call.loud'

const now = () => Date.now() / 1000

/**
 * Calls a project, or Mr. Wolf himself. The call goes on without the page being looked at: what
 * moves it is the sound that comes and goes, and no clock of the page, which a phone stops.
 */
export function dial(project: string | null): Call {
  let shown: Shown = { ...SILENCE, phase: 'calling', muted: false }
  const watchers = new Set<() => void>()
  const level: Call['level'] = { current: undefined }
  const texts = new Map<number, string>()
  let last = GREETING
  let greeting = ''
  let greeted = false
  let held: string | undefined
  let dropped: number | undefined
  let socket: WebSocket | undefined
  let microphone: Microphone | undefined
  let voice: Voice | undefined
  let taken = ANY

  const show = (part: Partial<Shown>) => {
    shown = { ...shown, ...part }
    for (const told of watchers) told()
  }
  const send = (what: CallInput | Int16Array<ArrayBuffer>) => {
    if (socket?.readyState === WebSocket.OPEN) socket.send(what instanceof Int16Array ? what : JSON.stringify(what))
  }
  const over = (ended: End) => {
    if (shown.phase === 'over') return
    show({ phase: 'over', ended, until: now(), hearing: '', doing: undefined, speaking: false })
    removeEventListener('pagehide', hangUp)
    navigator.mediaDevices.removeEventListener('devicechange', reroute)
    microphone?.close()
    voice?.close()
    socket?.close()
  }
  const hangUp = () => {
    send({ type: 'hang.up' })
    over('said')
  }

  hush()
  const greetingReady = takeGreeting()
  const playing = {
    onStart: (piece: number) =>
      show({ ...say(shown, texts.get(piece) ?? ''), phase: 'open', since: shown.since ?? now() }),
    onPlayed: (piece: number) => {
      texts.delete(piece)
      if (piece === GREETING) greeted = true
      else send({ type: 'played', piece })
      show({ speaking: false })
    },
  }

  const told = (what: CallOutput) => {
    if (what.type === 'ended') return over(what.why)
    if (what.type === 'opened') {
      held = what.call
      dropped = undefined
      if (shown.since) show({ phase: 'open' })
      return
    }
    if (what.type === 'spoken') texts.set(what.piece, what.text)
    if (what.type === 'ducked') voice?.duck(what.low)
    if (what.type === 'hushed') {
      voice?.hush()
      texts.clear()
    }
    show(follow(shown, what))
  }
  const sounded = (data: ArrayBuffer) => {
    const piece = new DataView(data).getUint32(0)
    if (piece > last) {
      last = piece
      voice?.play(piece, data.slice(NUMBER))
    } else if (!voice?.has(piece)) {
      // Heard while the link was down, so the server was never told.
      texts.delete(piece)
      send({ type: 'played', piece })
    }
  }

  const pickUp = async () => {
    try {
      const { id, text, sound } = await greetingReady
      greeting = id
      texts.set(GREETING, text)
      if (shown.phase !== 'over') voice?.play(GREETING, sound)
    } catch {
      // With no recording he picks up in silence, and listens.
      greeted = true
      show({ phase: 'open', since: now() })
    }
    connect()
  }
  const connect = () => {
    if (shown.phase === 'over') return
    socket = api.call(project, language(), held ? { held } : { greeting })
    socket.onmessage = ({ data }: MessageEvent<string | ArrayBuffer>) => {
      if (shown.phase === 'over') return
      if (typeof data === 'string') told(JSON.parse(data) as CallOutput)
      else sounded(data)
    }
    socket.onclose = ({ code }) => {
      if (shown.phase === 'over') return
      dropped ??= Date.now()
      if (code === OVER || Date.now() - dropped > HELD) return over('lost')
      if (code >= REFUSED) return over('failed')
      if (shown.since) show({ phase: 'away', doing: undefined })
      setTimeout(connect, AGAIN_AFTER)
    }
  }

  const heard = (sound: Int16Array<ArrayBuffer>) => {
    // He is not to be spoken over yet: what hears the person is coming up meanwhile.
    if (greeted) send(sound)
    level.current?.(Math.max(shown.muted ? 0 : loudness(sound), voice?.level() ?? 0))
  }
  /** Changes the microphone, and with it where a phone sounds. */
  const take = async (device: string) => {
    const opened = await openMicrophone(heard, () => lost(opened), device)
    if (shown.phase === 'over') return opened.close()
    opened.mute(shown.muted)
    // Only now: with none open, a phone takes the call for over.
    microphone?.close()
    microphone = opened
    taken = device
    voice?.reopen()
  }
  const route = async () => {
    if (shown.phase === 'over') return
    const found = await routes()
    const loud = kept(LOUD)
    const device = found ? found[loud ? 'loud' : 'quiet'] : ANY
    if (!microphone || device !== taken) await take(device)
    show({ loud: found && loud })
  }
  let routing = Promise.resolve()
  /** One at a time. One that could not be taken leaves the call where it was. */
  const reroute = () =>
    (routing = routing.then(route).catch((error: Error) => {
      if (!microphone) over(error.name === 'NotAllowedError' ? 'denied' : 'missing')
    }))
  /** A headset that is taken off takes its microphone along, and the call goes on without it. */
  const lost = (gone: Microphone) => {
    if (gone !== microphone) return
    gone.close()
    microphone = undefined
    void reroute()
  }
  const answer = async () => {
    await reroute()
    // The names are kept from a page until it is given a microphone: the first call finds them now.
    if (taken === ANY) await reroute()
    if (shown.phase === 'over') return
    navigator.mediaDevices.addEventListener('devicechange', reroute)
    // Not before: a phone keeps apart the sound opened with the microphone and any other.
    voice = openVoice(playing)
    await pickUp()
  }

  addEventListener('pagehide', hangUp)
  void answer()

  return {
    project,
    shown: () => shown,
    subscribe: (watcher) => {
      watchers.add(watcher)
      return () => watchers.delete(watcher)
    },
    level,
    mute: (muted) => {
      microphone?.mute(muted)
      show({ muted })
    },
    speakLoud: (loud) => {
      keep(LOUD, loud)
      void reroute()
    },
    hangUp,
  }
}
