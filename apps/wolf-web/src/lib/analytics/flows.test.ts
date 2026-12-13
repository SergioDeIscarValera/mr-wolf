import { expect, test } from 'vitest'
import { alluvial } from '@/lib/analytics/flows'

test('ribbons leave each node stacked within it, and every row is carried through each column', () => {
  const paths = [
    ['car', 'opus', 'done'],
    ['car', 'opus', 'done'],
    ['van', 'opus', 'failed'],
    ['van', 'haiku', 'done'],
  ]
  const { nodes, ribbons } = alluvial(paths, 100, 10)
  const opus = nodes.find(({ column, key }) => column === 1 && key === 'opus')
  expect(opus?.value).toBe(3)
  for (const column of [0, 1]) {
    expect(ribbons.filter(({ from }) => from.column === column).reduce((sum, { value }) => sum + value, 0)).toBe(4)
  }
  const leaving = ribbons.filter(({ from }) => from === opus).toSorted((one, other) => one.out - other.out)
  leaving.reduce((top, ribbon) => {
    expect(ribbon.out).toBeCloseTo(top)
    return top + ribbon.width
  }, 0)
})
