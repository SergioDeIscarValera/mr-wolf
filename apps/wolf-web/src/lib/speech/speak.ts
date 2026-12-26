import type { Speech } from '@/contracts.gen'
import { api } from '@/lib/api'

export type Phase = 'loading' | 'playing' | 'paused'

export interface Listener {
  onPhase: (phase: Phase) => void
  /** How much of it was heard, from 0 to 1. */
  onProgress: (share: number) => void
  /** It was heard whole, or somebody stopped it. */
  onEnd: () => void
  onFail: () => void
}

export interface Speaking {
  /** Pauses it, or goes on from there. */
  toggle: () => void
  stop: () => void
}

const SILENCE = 'data:audio/wav;base64,UklGRjQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YRAAAAAAAAAAAAAAAAAAAAAAAAAA'

/** A piece is nearly always there in time: only one that is late is worth telling. */
const LATE_MS = 150

let speaking: Speaking | undefined

/** One voice at a time: whatever is being said stops. */
export const hush = () => speaking?.stop()

/** Has the voice up before it is asked for anything: a mark alone is nothing to say. */
export const wake = () => void api.say({ text: '.', language: 'en' }).catch(() => {})

/** Says the pieces one after another. Called from a press: a browser lets no page speak unasked. */
export function speak(pieces: string[], language: Speech['language'], on: Listener): Speaking {
  hush()
  const audio = new Audio(SILENCE)
  // Safari lets a player speak later only if it already did during the press.
  audio.play().catch(() => {})
  const leaving = new AbortController()
  const { signal } = leaving
  const total = pieces.reduce((sum, piece) => sum + piece.length, 0)
  let paused = false
  let loaded = false

  const ask = (text: string | undefined) => {
    const sound = text === undefined ? Promise.resolve(undefined) : api.say({ text, language }, signal)
    // Whoever plays it hears of the failure: until then it is nobody's.
    sound.catch(() => {})
    return sound
  }

  const start = () => {
    if (paused) return
    on.onPhase('playing')
    audio.play().catch(() => {})
  }

  const hear = async (sound: Blob, before: number, length: number) => {
    const url = URL.createObjectURL(sound)
    const heard = new AbortController()
    const until = { signal: heard.signal }
    try {
      await new Promise<void>((resolve, reject) => {
        // The silence before it may end just now: that is not the end of this.
        audio.addEventListener('ended', () => audio.ended && resolve(), until)
        audio.addEventListener('error', reject, until)
        signal.addEventListener('abort', reject, until)
        audio.addEventListener(
          'timeupdate',
          () => on.onProgress((before + (length * audio.currentTime) / (audio.duration || Infinity)) / total),
          until,
        )
        audio.src = url
        loaded = true
        start()
      })
    } finally {
      loaded = false
      heard.abort()
      URL.revokeObjectURL(url)
    }
  }

  const arrived = async (coming: Promise<Blob | undefined>) => {
    const late = setTimeout(() => !paused && on.onPhase('loading'), LATE_MS)
    try {
      return await coming
    } finally {
      clearTimeout(late)
    }
  }

  const say = async () => {
    let before = 0
    let coming = ask(pieces[0])
    for (const [at, { length }] of pieces.entries()) {
      const sound = await arrived(coming)
      signal.throwIfAborted()
      coming = ask(pieces[at + 1])
      if (sound) await hear(sound, before, length)
      before += length
    }
  }

  const own: Speaking = {
    toggle: () => {
      paused = !paused
      if (paused) {
        audio.pause()
        on.onPhase('paused')
      } else if (loaded) start()
      else on.onPhase('loading')
    },
    stop: () => leaving.abort(),
  }
  const done = (tell: () => void) => {
    if (speaking === own) speaking = undefined
    audio.pause()
    tell()
  }
  speaking = own
  say().then(
    () => done(on.onEnd),
    () => done(signal.aborted ? on.onEnd : on.onFail),
  )
  return own
}
