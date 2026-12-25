import { RATE, resampler } from './resample'

// What the thread that draws the sound knows, which the types of a page do not.
declare const sampleRate: number
declare function registerProcessor(name: string, processor: unknown): void
declare class AudioWorkletProcessor {
  readonly port: MessagePort
}

/** A twentieth of a second: all that is lost of what was said when the microphone is closed. */
const CHUNK = RATE / 20

class Tap extends AudioWorkletProcessor {
  chunk = new Int16Array(CHUNK)
  filled = 0
  hear = resampler(sampleRate, (sample) => {
    this.chunk[this.filled++] = sample
    if (this.filled < CHUNK) return
    this.port.postMessage(this.chunk, [this.chunk.buffer])
    this.chunk = new Int16Array(CHUNK)
    this.filled = 0
  })

  process([[sound]]: Float32Array[][]): boolean {
    if (sound) this.hear(sound)
    return true
  }
}

registerProcessor('tap', Tap)
