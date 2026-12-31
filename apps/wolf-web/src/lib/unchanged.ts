/** The value already held when the new one says the same: nothing is drawn again for it. */
export const unchanged =
  <T,>(next: T) =>
  (held: T) =>
    JSON.stringify(held) === JSON.stringify(next) ? held : next
