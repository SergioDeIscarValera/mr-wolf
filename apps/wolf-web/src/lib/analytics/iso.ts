/**
 * Isometric projection: `x` runs down to the right, `y` down to the left, `z` straight up, all in
 * the same unit `scale`. Thirty degrees each way, as a drafting table draws it.
 */
const COS = Math.cos(Math.PI / 6)
const SIN = Math.sin(Math.PI / 6)

export type Projected = [number, number]

export interface Iso {
  at: (x: number, y: number, z?: number) => Projected
  scale: number
}

export function iso(scale: number, origin: Projected = [0, 0]): Iso {
  return {
    scale,
    at: (x, y, z = 0) => [origin[0] + (x - y) * COS * scale, origin[1] + (x + y) * SIN * scale - z * scale],
  }
}

/** How wide and how deep on screen a floor of `x` by `y` is, at scale one. */
export const footprint = (x: number, y: number) => ({ width: (x + y) * COS, height: (x + y) * SIN })

const points = (corners: Projected[]) => corners.map(([x, y]) => `${Math.round(x * 10) / 10},${Math.round(y * 10) / 10}`).join(' ')

export interface Faces {
  top: string
  left: string
  right: string
}

/** The three faces of a box seen from the front corner: its top, its left side and its right. */
export function prism({ at }: Iso, x: number, y: number, width: number, depth: number, z: number, height: number): Faces {
  const [x1, y1, top] = [x + width, y + depth, z + height]
  return {
    top: points([at(x, y, top), at(x1, y, top), at(x1, y1, top), at(x, y1, top)]),
    left: points([at(x, y1, z), at(x1, y1, z), at(x1, y1, top), at(x, y1, top)]),
    right: points([at(x1, y, z), at(x1, y1, z), at(x1, y1, top), at(x1, y, top)]),
  }
}

/** A flat parallelogram on the floor, for grounds and grids. */
export const floor = ({ at }: Iso, x: number, y: number, width: number, depth: number, z = 0) =>
  points([at(x, y, z), at(x + width, y, z), at(x + width, y + depth, z), at(x, y + depth, z)])

/** A face in shade: the side away from the light is darker. */
export const shade = (colour: string, dark: number) => `color-mix(in oklch, ${colour} ${100 - dark}%, black)`

const ARC_STEP = Math.PI / 36

const along = (start: number, end: number) => {
  const steps = Math.max(1, Math.ceil(Math.abs(end - start) / ARC_STEP))
  return Array.from({ length: steps + 1 }, (_, index) => start + ((end - start) * index) / steps)
}

/**
 * A slice of a ring standing on the floor about (`cx`, `cy`), from angle `start` to `end` in
 * radians: every face it has, to be painted in the order given, walls first and the top last.
 */
export function wedge({ at }: Iso, cx: number, cy: number, inner: number, outer: number, start: number, end: number, z: number, height: number) {
  const top = z + height
  const ring = (radius: number, level: number, angles: number[]) => angles.map((angle) => at(cx + radius * Math.cos(angle), cy + radius * Math.sin(angle), level))
  const forth = along(start, end)
  const back = forth.toReversed()
  const side = (angle: number) => points([...ring(inner, z, [angle]), ...ring(outer, z, [angle]), ...ring(outer, top, [angle]), ...ring(inner, top, [angle])])
  return {
    walls: [
      points([...ring(inner, z, forth), ...ring(inner, top, back)]),
      side(start),
      side(end),
      points([...ring(outer, z, forth), ...ring(outer, top, back)]),
    ],
    top: points([...ring(outer, top, forth), ...ring(inner, top, back)]),
  }
}

export interface Footing {
  x: number
  y: number
  width: number
  depth: number
}

/**
 * Boxes that stand side by side on the floor, in the order to paint them: one lies behind another
 * when it ends before the other begins along either axis, and is painted first.
 */
export function backToFront<T extends Footing>(boxes: T[]): T[] {
  const behind = (one: T, other: T) => one.x + one.width <= other.x + 1e-9 || one.y + one.depth <= other.y + 1e-9
  const left = [...boxes]
  const order: T[] = []
  while (left.length) {
    const next = left.findIndex((box) => !left.some((other) => other !== box && behind(other, box)))
    order.push(...left.splice(Math.max(0, next), 1))
  }
  return order
}
