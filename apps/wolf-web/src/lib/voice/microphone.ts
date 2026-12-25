import tap from './tap.worklet.ts?worker&url'

/** Whether this page may ask for a microphone: a browser gives it over HTTPS or on localhost only. */
export const hasMicrophone = () => window.isSecureContext && !!navigator.mediaDevices

/**
 * Opens the microphone and hands over what it hears, until the function it answers with is called.
 * `onLost` is told when the browser or the phone takes the microphone away.
 */
export async function openMicrophone(onSound: (sound: Int16Array<ArrayBuffer>) => void, onLost: () => void) {
  // Made before anything is awaited: a phone lets sound start only under the finger that asked.
  const context = new AudioContext()
  let stream: MediaStream | undefined
  let awake: WakeLockSentinel | undefined
  const close = () => {
    for (const track of stream?.getTracks() ?? []) track.stop()
    void context.close()
    void awake?.release()
  }
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } })
    await context.audioWorklet.addModule(tap)
    await context.resume()
  } catch (error) {
    close()
    throw error
  }
  const heard = new AudioWorkletNode(context, 'tap')
  heard.port.onmessage = ({ data }: MessageEvent<Int16Array<ArrayBuffer>>) => onSound(data)
  // It plays nothing, but a browser runs only what leads to the speakers.
  context.createMediaStreamSource(stream).connect(heard).connect(context.destination)
  stream.getAudioTracks()[0].onended = onLost
  // Nobody touches the screen while they speak, and a phone that sleeps stops listening.
  awake = await navigator.wakeLock?.request('screen').catch(() => undefined)
  return close
}
