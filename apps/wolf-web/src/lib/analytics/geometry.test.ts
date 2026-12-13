import { expect, test } from 'vitest'
import { river, smooth } from '@/lib/analytics/geometry'

test('a river centres its layers, the largest in the middle', () => {
  const { order, floors, tops } = river([
    [1, 1],
    [4, 4],
    [2, 2],
  ])
  expect(order[1]).toBe(1)
  expect(floors[order[0]][0]).toBe(-3.5)
  expect(tops[order[2]][1]).toBe(3.5)
})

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
