/**
 * Puts text on the clipboard. A server reached over plain HTTP is no secure context, and there
 * the browser has no clipboard to write to: the old way, a selection copied, still works, and
 * the focus goes back to where it was.
 */
export async function copy(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    const was = document.activeElement
    const field = document.createElement('textarea')
    field.value = text
    field.setAttribute('readonly', '')
    field.style.position = 'fixed'
    field.style.opacity = '0'
    // An open window takes the focus back from anything outside it.
    const place = was?.closest('[role=dialog]') ?? document.body
    place.append(field)
    field.focus()
    field.select()
    const copied = document.execCommand('copy')
    field.remove()
    if (was instanceof HTMLElement) was.focus()
    return copied
  }
}
