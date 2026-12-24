export type Scale = (value: number) => number

export function linear([d0, d1]: [number, number], [r0, r1]: [number, number]): Scale {
  const span = d1 - d0 || 1
  return (value) => r0 + ((value - d0) / span) * (r1 - r0)
}

/** Area follows the value: a circle or a band twice as wide holds four times as much. */
export function sqrt([d0, d1]: [number, number], range: [number, number]): Scale {
  const inner = linear([Math.sqrt(d0), Math.sqrt(d1)], range)
  return (value) => inner(Math.sqrt(Math.max(0, value)))
}

/** For lengths of time that go from seconds to hours. Nothing reaches below `d0`. */
export function log([d0, d1]: [number, number], range: [number, number]): Scale {
  const inner = linear([Math.log(d0), Math.log(d1)], range)
  return (value) => inner(Math.log(Math.max(d0, value)))
}

/** Round steps from zero to past `top`: 1, 2 or 5 of a power of ten. */
export function ticks(top: number, count = 4): number[] {
  if (top <= 0) return [0]
  const rough = top / count
  const power = 10 ** Math.floor(Math.log10(rough))
  const step = [1, 2, 5, 10].map((times) => times * power).find((step) => step >= rough) ?? power * 10
  return Array.from({ length: Math.ceil(top / step) + 1 }, (_, index) => index * step)
}

export const clamp = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value))

/** Keeps, of marks given in order, those at least `least` past the one kept before. */
export function spaced<T>(place: (mark: T) => number, least: number): (mark: T) => boolean {
  let kept = -Infinity
  return (mark) => {
    if (place(mark) - kept < least) return false
    kept = place(mark)
    return true
  }
}
