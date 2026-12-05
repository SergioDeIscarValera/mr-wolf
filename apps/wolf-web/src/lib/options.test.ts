import { expect, test } from 'vitest'
import { modelLabel } from '@/lib/options'

test('a model the CLI names is read as a person names it', () => {
  expect(modelLabel('claude-opus-5-5')).toBe('Opus 5.5')
  expect(modelLabel('claude-haiku-4-5-20251001')).toBe('Haiku 4.5')
  expect(modelLabel('claude-sonnet-5')).toBe('Sonnet 5')
  expect(modelLabel('<synthetic>')).toBe('<synthetic>')
})
