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

export interface Box {
  x: number
  y: number
  width: number
  height: number
}

/** Rectangles whose areas follow the values, kept as near square as they go (squarified). */
export function squarify<T>(items: T[], value: (item: T) => number, box: Box): (Box & { item: T })[] {
  const total = items.reduce((sum, item) => sum + value(item), 0)
  if (total <= 0 || box.width <= 0 || box.height <= 0) return []
  const scale = (box.width * box.height) / total
  const queue = [...items].sort((one, other) => value(other) - value(one))
  const placed: (Box & { item: T })[] = []
  let free = { ...box }
  const worst = (row: T[], side: number) => {
    const areas = row.map((item) => value(item) * scale)
    const sum = areas.reduce((all, area) => all + area, 0)
    return Math.max(...areas.map((area) => Math.max((side * side * area) / (sum * sum), (sum * sum) / (side * side * area))))
  }
  while (queue.length > 0) {
    const side = Math.min(free.width, free.height)
    const row = [queue.shift() as T]
    while (queue.length > 0 && worst([...row, queue[0]], side) <= worst(row, side)) row.push(queue.shift() as T)
    const sum = row.reduce((all, item) => all + value(item) * scale, 0)
    const across = free.width >= free.height
    const thickness = sum / (across ? free.height : free.width)
    let offset = 0
    for (const item of row) {
      const length = (value(item) * scale) / thickness
      placed.push(
        across
          ? { item, x: free.x, y: free.y + offset, width: thickness, height: length }
          : { item, x: free.x + offset, y: free.y, width: length, height: thickness },
      )
      offset += length
    }
    free = across
      ? { ...free, x: free.x + thickness, width: free.width - thickness }
      : { ...free, y: free.y + thickness, height: free.height - thickness }
  }
  return placed
}

/**
 * Dots at their x, each moved up or down to the nearest place clear of those already set: a swarm
 * whose width at any x says how many fell there. Sorted by x, so it only looks back as far as a dot
 * could reach.
 */
export function swarm<T>(items: T[], x: (item: T) => number, radius: (item: T) => number, gap = 1): (T & { x: number; y: number; r: number })[] {
  const dots = items.map((item) => ({ ...item, x: x(item), y: 0, r: radius(item) })).sort((one, other) => one.x - other.x)
  const placed: typeof dots = []
  for (const dot of dots) {
    const near = placed.filter((other) => dot.x - other.x < dot.r + other.r + gap)
    const clear = (y: number) => near.every((other) => (dot.x - other.x) ** 2 + (y - other.y) ** 2 >= (dot.r + other.r + gap) ** 2)
    const tries = [0, ...near.flatMap((other) => {
      const reach = dot.r + other.r + gap
      const rise = Math.sqrt(Math.max(0, reach ** 2 - (dot.x - other.x) ** 2))
      return [other.y + rise, other.y - rise]
    })].sort((one, other) => Math.abs(one) - Math.abs(other))
    dot.y = tries.find(clear) ?? 0
    placed.push(dot)
  }
  return placed
}
