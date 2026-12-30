/**
 * Where a phone sounds. Chromium on Android lists the places as microphones, by these names in any
 * language, and taking one moves the voice along with it: no other browser lets a page choose.
 */
const LOUD = 'Speakerphone'
const EAR = 'Headset earpiece'
const HEADSETS = ['Wired headset', 'Bluetooth headset', 'USB audio']

/** Left to itself, the phone takes the headset somebody wears. */
const DEFAULT = 'default'

/** Whichever the browser would choose. */
export const ANY = ''

interface Routes {
  loud: string
  quiet: string
}

/** The microphone to take for each; none where there is nothing to choose. */
export async function routes(): Promise<Routes | undefined> {
  const devices = await navigator.mediaDevices.enumerateDevices()
  const named = (label: string) => devices.find((one) => one.kind === 'audioinput' && one.label === label)?.deviceId
  const loud = named(LOUD)
  const quiet = HEADSETS.some(named) ? DEFAULT : named(EAR)
  return loud !== undefined && quiet !== undefined ? { loud, quiet } : undefined
}
