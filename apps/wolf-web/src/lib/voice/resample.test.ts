import { expect, test } from 'vitest'
import { RATE, resampler } from '@/lib/voice/resample'

/** A second of a tone, as a microphone of that rate hears it, 128 samples at a time. */
function heard(rate: number, pitch: number): number[] {
  const samples: number[] = []
  const hear = resampler(rate, (sample) => samples.push(sample))
  const sound = Float32Array.from({ length: rate }, (_, at) => Math.sin((2 * Math.PI * pitch * at) / rate) / 2)
  for (let at = 0; at < rate; at += 128) hear(sound.subarray(at, at + 128))
  return samples
}

test.each([8_000, 16_000, 44_100, 48_000])('a second at %i Hz is a second at the rate of the server, at its pitch', (rate) => {
  const samples = heard(rate, 440)
  expect(Math.abs(samples.length - RATE)).toBeLessThanOrEqual(1)
  const rises = samples.filter((sample, at) => at > 0 && samples[at - 1] < 0 && sample >= 0).length
  expect(Math.abs(rises - 440)).toBeLessThanOrEqual(1)
  expect(Math.max(...samples) / 0x7fff).toBeCloseTo(0.5, 1)
})

test('a sound louder than it can write is cut, not turned over', () => {
  const samples: number[] = []
  resampler(RATE, (sample) => samples.push(sample))(new Float32Array([1.5, -1.5]))
  expect(samples).toEqual([0x7fff, -0x7fff])
})
