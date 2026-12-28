export const SHAPES = ['landscape', 'portrait'] as const
export type Shape = (typeof SHAPES)[number]

/** Where each part of a poster goes, in points: the picture has two dots to each. */
export interface Layout {
  width: number
  height: number
  margin: number
  hero: { top: number; size: number; room: number }
  facts: { top: number; column: number; row: number; columns: number }
  stage: { left: number; right: number; top: number; bottom: number }
  /** The band at the foot, with the lines of the address and of what it is about from its top. */
  band: { height: number; address: number; tagline: { line: number; align: 'left' | 'right' } }
}

/** The shapes a social network shows whole: 16:9 on a desk, 4:5 on a phone. */
export const LAYOUTS: Record<Shape, Layout> = {
  landscape: {
    width: 1200,
    height: 675,
    margin: 56,
    hero: { top: 172, size: 128, room: 470 },
    facts: { top: 404, column: 235, row: 68, columns: 2 },
    stage: { left: 500, right: 1168, top: 158, bottom: 579 },
    band: { height: 68, address: 41, tagline: { line: 41, align: 'right' } },
  },
  portrait: {
    width: 720,
    height: 900,
    margin: 44,
    hero: { top: 172, size: 132, room: 600 },
    facts: { top: 702, column: 222, row: 64, columns: 3 },
    stage: { left: 32, right: 688, top: 336, bottom: 666 },
    band: { height: 88, address: 39, tagline: { line: 67, align: 'left' } },
  },
}
