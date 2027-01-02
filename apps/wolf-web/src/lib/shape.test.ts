import { expect, test } from 'vitest'
import { shapeOf } from '@/lib/shape'

test.each([
  ['a desk', 1248, 816, 'wide'],
  ['a phone', 390, 732, 'tall'],
  ['a phone with its keyboard up', 390, 400, 'short'],
  ['a small phone lying on its side', 667, 283, 'flat'],
  ['a large phone lying on its side', 932, 342, 'flat'],
  ['a tablet', 768, 976, 'tall'],
  ['a tablet on its side with its keyboard up', 992, 320, 'wide'],
])('%s', (_, width, height, shape) => expect(shapeOf({ width, height })).toBe(shape))
