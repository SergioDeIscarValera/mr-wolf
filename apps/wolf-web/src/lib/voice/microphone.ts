import { stayAwake } from '@/lib/awake'
import { openSound } from './sound'
import tap from './tap.worklet.ts?worker&url'

/** Whether this page may ask for a microphone: a browser gives it over HTTPS or on localhost only. */
export const hasMicrophone = () => window.isSecureContext && !!navigator.mediaDevices

export interface Microphone {
  /** It stays open, and what it hands over is silence. */
  mute: (muted: boolean) => void
  close: () => void
}

/**
 * Opens the microphone and hands over what it hears, until it is closed. It is the one the browser
 * would choose, unless `device` names another.
 * `onLost` is told when the browser or the phone takes the microphone away.
 */
export async function openMicrophone(
  onSound: (sound: Int16Array<ArrayBuffer>) => void,
  onLost: () => void,
  device = '',
): Promise<Microphone> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, ...(device && { deviceId: { exact: device } }) },
  })
  const context = openSound()
  // Nobody touches the screen while they speak, and a phone that sleeps stops listening.
  const letSleep = stayAwake()
  const close = () => {
    for (const track of stream.getTracks()) track.stop()
    void context.close()
    letSleep()
  }
  try {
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
  const [track] = stream.getAudioTracks()
  track.onended = onLost
  return { mute: (muted) => void (track.enabled = !muted), close }
}
