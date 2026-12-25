/** What the server hears: 16-bit samples of one channel, this many a second. */
export const RATE = 16_000

/**
 * Sound at the rate of a microphone, handed over at `RATE`: each sample is the mean of the ones it
 * stands for. The browser is not asked to do it: Firefox refuses a microphone at another rate than
 * its own, and Safari loses samples.
 */
export function resampler(rate: number, take: (sample: number) => void) {
  const span = rate / RATE
  let sum = 0
  let held = 0
  return (sound: Float32Array) => {
    for (const sample of sound) {
      let left = 1
      while (left >= span - held) {
        const missing = span - held
        const mean = (sum + sample * missing) / span
        take(Math.round(Math.max(-1, Math.min(1, mean)) * 0x7fff))
        left -= missing
        sum = held = 0
      }
      sum += sample * left
      held += left
    }
  }
}
