import { loudness } from '@/lib/voice/dictate'
import { openSound } from '@/lib/voice/sound'

interface Listener {
  /** It starts to be heard. */
  onStart: (piece: number) => void
  /** It was heard whole. */
  onPlayed: (piece: number) => void
}

/** Lower than whoever speaks over it, and still there. */
const LOW = 0.2
/** How long it takes to go down or up, in seconds: at once, it clicks. */
const SLOPE = 0.04

interface Sounding {
  buffer: AudioBuffer
  source: AudioBufferSourceNode
  /** When its first sample was, or would have been, heard. */
  began: number
}

function open() {
  const context = openSound()
  const volume = context.createGain()
  const meter = context.createAnalyser()
  volume.connect(meter).connect(context.destination)
  return { context, volume, meter }
}

export type Voice = ReturnType<typeof openVoice>

/** The voice at the other end: it plays each piece after the one before. */
export function openVoice({ onStart, onPlayed }: Listener) {
  let output = open()
  const moment = new Float32Array(output.meter.fftSize)
  /** What is still to be heard, in order; a piece has no sound yet while it is read. */
  const queue = new Map<number, Sounding | undefined>()
  let reading = Promise.resolve()
  let until = 0

  const first = () => queue.keys().next().value
  const over = (piece: number) => {
    // One that was hushed ends too, and nobody heard it.
    if (!queue.delete(piece)) return
    onPlayed(piece)
    const next = first()
    if (next !== undefined && queue.get(next)) onStart(next)
  }
  /** Has a piece be heard after those before it, from `heard` seconds into it. */
  const line = (piece: number, buffer: AudioBuffer, heard = 0) => {
    const { context, volume } = output
    const source = new AudioBufferSourceNode(context, { buffer })
    source.onended = () => over(piece)
    source.connect(volume)
    const at = Math.max(context.currentTime, until)
    source.start(at, heard)
    until = at + buffer.duration - heard
    queue.set(piece, { buffer, source, began: at - heard })
  }
  const read = async (piece: number, wave: ArrayBuffer) => {
    const buffer = await output.context.decodeAudioData(wave)
    if (!queue.has(piece)) return
    line(piece, buffer)
    if (first() === piece) onStart(piece)
  }
  const level = (gain: number) => output.volume.gain.setTargetAtTime(gain, output.context.currentTime, SLOPE)

  return {
    play: (piece: number, wave: ArrayBuffer) => {
      queue.set(piece, undefined)
      reading = reading.then(() => read(piece, wave)).catch(() => over(piece))
    },
    has: (piece: number) => queue.has(piece),
    duck: (low: boolean) => level(low ? LOW : 1),
    hush: () => {
      const left = [...queue.values()]
      queue.clear()
      until = 0
      for (const one of left) one?.source.stop()
      level(1)
    },
    /** Goes on from where it was, on what the machine sounds through now: a phone that changes it
     * leaves behind the sound that was open. */
    reopen: () => {
      const { context, volume } = output
      const now = context.currentTime
      output = open()
      output.volume.gain.value = volume.gain.value
      until = 0
      for (const [piece, one] of queue) {
        if (!one) continue
        one.source.onended = null
        line(piece, one.buffer, Math.max(0, now - one.began))
      }
      void context.close()
    },
    level: () => {
      output.meter.getFloatTimeDomainData(moment)
      return loudness(moment, 1)
    },
    close: () => void output.context.close(),
  }
}
