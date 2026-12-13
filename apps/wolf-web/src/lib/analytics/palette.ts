/**
 * The poster in eight hues, stepped to one lightness band so none shouts over the rest, and
 * checked for colour blindness against the card they are drawn on. Their order is fixed: the
 * first entity takes the first hue, always.
 */
export const SERIES = ['#c1960b', '#de3c37', '#10a6ad', '#9b6bce', '#62ae50', '#ca4b85', '#dd7b2b', '#3a84ca'] as const
export const OTHER = '#7d776c'
export const OTHERS = '\u0000other'

/** A hue for each of the first keys and one grey for the rest: what does not fit is "Other". */
export function hues(keys: string[], room = SERIES.length - 1): Map<string, string> {
  return new Map([...keys.slice(0, room).map((key, index) => [key, SERIES[index]] as const), [OTHERS, OTHER]])
}

export const hueOf = (colours: Map<string, string>, key: string) => colours.get(key) ?? OTHER

/** `claude-opus-5-5` as a person says it: Opus 5.5. */
export function modelName(model: string): string {
  const match = /^claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?:-\d{8})?$/.exec(model)
  if (!match) return model
  const [, family, major, minor] = match
  return `${family[0].toUpperCase()}${family.slice(1)} ${minor ? `${major}.${minor}` : major}`
}
