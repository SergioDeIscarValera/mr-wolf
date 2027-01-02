/** How the chat and the cards share the page. */
export type Shape = 'wide' | 'flat' | 'tall' | 'short'

// From here on each half has the room of a phone or more, and no phone is this wide.
const WIDE_PX = 960
// A phone lying on its side has no less, and none that stands has as much.
const FLAT_PX = 560
// A phone with its keyboard up, or lying on its side, has less.
const TALL_PX = 490

/** Side by side in halves, or with a list as the side; else one over the other, with half the height for the cards or a row. */
export function shapeOf({ width, height }: { width: number; height: number }): Shape {
  if (width >= WIDE_PX) return 'wide'
  if (height >= TALL_PX) return 'tall'
  return width >= FLAT_PX ? 'flat' : 'short'
}

export const isBeside = (shape?: Shape) => shape === 'wide' || shape === 'flat'
