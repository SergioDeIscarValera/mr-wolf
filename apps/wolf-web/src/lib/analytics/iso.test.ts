import { expect, test } from 'vitest'
import { backToFront, iso, prism, wedge } from '@/lib/analytics/iso'

test('a point higher up stands higher on the screen, and the floor runs down both ways', () => {
  const { at } = iso(10)
  expect(at(0, 0, 1)[1]).toBeLessThan(at(0, 0, 0)[1])
  expect(at(1, 0)[0]).toBeGreaterThan(0)
  expect(at(0, 1)[0]).toBeLessThan(0)
  expect(at(1, 0)[1]).toBeCloseTo(at(0, 1)[1])
})

test('a box of no height has a top that lies on its floor', () => {
  const projection = iso(10)
  const faces = prism(projection, 0, 0, 1, 1, 0, 0)
  expect(faces.top).toBe('0,0 8.7,5 0,10 -8.7,5')
})

test('a slice of a ring closes on itself and keeps its top for last', () => {
  const faces = wedge(iso(10), 0, 0, 1, 2, 0, Math.PI / 2, 0, 1)
  expect(faces.walls).toHaveLength(4)
  expect(faces.top.split(' ')).toHaveLength(2 * 19)
})

test('boxes are painted from the back, whichever axis puts one behind another', () => {
  const front = { x: 2, y: 2, width: 1, depth: 1 }
  const left = { x: 0, y: 2, width: 2, depth: 1 }
  const back = { x: 0, y: 0, width: 3, depth: 2 }
  expect(backToFront([front, left, back])).toEqual([back, left, front])
})
