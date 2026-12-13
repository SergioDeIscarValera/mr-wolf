export type Point = [number, number]

const fixed = (value: number) => Math.round(value * 10) / 10

/**
 * A curve through every point that never swings past its neighbours (monotone cubic, after
 * Fritsch and Carlson): a peak drawn is a peak in the data, never an overshoot of the spline.
 */
export function smooth(points: Point[], start = 'M'): string {
  if (points.length === 0) return ''
  if (points.length < 3) return `${start}${points.map(([x, y]) => `${fixed(x)},${fixed(y)}`).join('L')}`
  const slopes = points.slice(1).map(([x, y], index) => (y - points[index][1]) / (x - points[index][0] || 1))
  const tangents = points.map((_, index) => {
    if (index === 0) return slopes[0]
    if (index === points.length - 1) return slopes[index - 1]
    const [before, after] = [slopes[index - 1], slopes[index]]
    return before * after <= 0 ? 0 : (3 * before * after) / (Math.max(before, after) * 2 + Math.min(before, after))
  })
  let path = `${start}${fixed(points[0][0])},${fixed(points[0][1])}`
  for (let index = 1; index < points.length; index++) {
    const [[x0, y0], [x1, y1]] = [points[index - 1], points[index]]
    const third = (x1 - x0) / 3
    path += `C${fixed(x0 + third)},${fixed(y0 + tangents[index - 1] * third)} ${fixed(x1 - third)},${fixed(y1 - tangents[index] * third)} ${fixed(x1)},${fixed(y1)}`
  }
  return path
}

/** The band between two curves over the same xs: along the top, back along the bottom. */
export const band = (top: Point[], bottom: Point[]) => `${smooth(top)}${smooth([...bottom].reverse(), 'L')}Z`

/**
 * Layers stacked about a centre line, as a river (the silhouette offset): the largest layers
 * sit in the middle, so the small ones ride its banks instead of sinking under it.
 */
export function river(layers: number[][]): { order: number[]; floors: number[][]; tops: number[][] } {
  const width = layers[0]?.length ?? 0
  const sizes = layers.map((layer) => layer.reduce((sum, value) => sum + value, 0))
  const bySize = sizes.map((_, index) => index).sort((one, other) => sizes[other] - sizes[one])
  const order: number[] = []
  bySize.forEach((layer, rank) => (rank % 2 ? order.push(layer) : order.unshift(layer)))
  const floors = layers.map(() => new Array<number>(width).fill(0))
  const tops = layers.map(() => new Array<number>(width).fill(0))
  for (let x = 0; x < width; x++) {
    let floor = -layers.reduce((sum, layer) => sum + layer[x], 0) / 2
    for (const layer of order) {
      floors[layer][x] = floor
      floor += layers[layer][x]
      tops[layer][x] = floor
    }
  }
  return { order, floors, tops }
}

/** Rectangles whose areas follow the values, kept as near square as they go (squarified). */
/**
 * Dots at their x, each moved up or down to the nearest place clear of those already set: a swarm
 * whose width at any x says how many fell there. Sorted by x, so it only looks back as far as a dot
 * could reach.
 */
