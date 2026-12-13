import { expect, test } from 'vitest'
import { river, smooth, squarify, swarm } from '@/lib/analytics/geometry'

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

test('tiles fill the box, each as large as its share', () => {
  const tiles = squarify([6, 3, 1], (value) => value, { x: 0, y: 0, width: 100, height: 50 })
  const area = ({ width, height }: { width: number; height: number }) => width * height
  expect(tiles.reduce((sum, tile) => sum + area(tile), 0)).toBeCloseTo(5000)
  expect(area(tiles[0]) / area(tiles[2])).toBeCloseTo(6)
})

test('dots of a swarm never overlap, and keep their x', () => {
  const dots = swarm([0, 1, 2, 3, 4, 5].map((index) => ({ index })), () => 50, () => 4, 1)
  expect(dots.every(({ x }) => x === 50)).toBe(true)
  for (const one of dots) for (const other of dots) if (one !== other) expect(Math.abs(one.y - other.y)).toBeGreaterThanOrEqual(9 - 1e-9)
})
