import { expect, test } from 'vitest'
import { smooth } from '@/lib/analytics/geometry'

test('a curve through flat points stays flat: no overshoot between equal values', () => {
  const path = smooth([
    [0, 5],
    [10, 5],
    [20, 0],
    [30, 5],
  ])
  const ys = [...path.matchAll(/[ C](-?[\d.]+),(-?[\d.]+)/g)].map(([, , y]) => Number(y))
  expect(Math.min(...ys)).toBeGreaterThanOrEqual(0)
  expect(Math.max(...ys)).toBeLessThanOrEqual(5)
})
