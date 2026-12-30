/**
 * Where a page sounds, once it holds a microphone: a phone takes what was open before it for music,
 * and keeps it quiet for a while. It goes on by itself when the phone stops it.
 */
export function openSound() {
  const context = new AudioContext()
  context.onstatechange = () => {
    if (context.state === 'suspended') void context.resume().catch(() => {})
  }
  return context
}
