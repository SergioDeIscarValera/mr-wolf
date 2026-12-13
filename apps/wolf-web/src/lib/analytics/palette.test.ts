import { expect, test } from 'vitest'
import { OTHER, SERIES, hueOf, hues, modelName } from '@/lib/analytics/palette'

test('the first keys take the hues in order, and the rest share one grey', () => {
  const keys = Array.from({ length: 10 }, (_, index) => `k${index}`)
  const colours = hues(keys)
  expect(hueOf(colours, 'k0')).toBe(SERIES[0])
  expect(hueOf(colours, 'k6')).toBe(SERIES[6])
  expect(hueOf(colours, 'k9')).toBe(OTHER)
})

test('a model is named as a person says it', () => {
  expect(modelName('claude-opus-5-5')).toBe('Opus 5.5')
  expect(modelName('claude-haiku-4-5-20251001')).toBe('Haiku 4.5')
  expect(modelName('claude-fable-5')).toBe('Fable 5')
  expect(modelName('gpt-x')).toBe('gpt-x')
})
