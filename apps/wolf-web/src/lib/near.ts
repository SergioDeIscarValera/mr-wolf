// How far from what is in sight the next page is fetched, so nobody waits for it.
const AHEAD = '800px 0px'

/** Calls `onNear` as the element comes near what its scroller shows. Returns how to stop. */
export function watchNear(element: Element, onNear: () => void) {
  if (typeof IntersectionObserver === 'undefined') return
  const observer = new IntersectionObserver(([{ isIntersecting }]) => isIntersecting && onNear(), {
    root: element.closest('.overflow-y-auto'),
    rootMargin: AHEAD,
  })
  observer.observe(element)
  return () => observer.disconnect()
}
