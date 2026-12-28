const PNG = 'image/png'
// Safari reads what it downloads some time after the press.
const KEPT_MS = 60_000

export const pictureOf = (canvas: HTMLCanvasElement) =>
  new Promise<Blob>((done, failed) =>
    canvas.toBlob((picture) => (picture ? done(picture) : failed(new Error('The picture is empty.'))), PNG),
  )

export function savePicture(picture: Blob, name: string) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(picture)
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), KEPT_MS)
}

/** A page over plain HTTP has no clipboard for pictures. */
export const copies = () => 'ClipboardItem' in window && navigator.clipboard !== undefined

export const copyPicture = (picture: Blob) => navigator.clipboard.write([new ClipboardItem({ [PNG]: picture })])

const parcel = (picture: Blob, name: string) => ({ files: [new File([picture], name, { type: PNG })] })

/** Whether the device has a sheet of its own to hand a picture to another app. */
export const shares = () => navigator.canShare?.(parcel(new Blob(), 'picture.png')) ?? false

/** Hands the picture to the app the person picks. Picking none is no failure. */
export async function sharePicture(picture: Blob, name: string, text: string) {
  try {
    await navigator.share({ ...parcel(picture, name), text })
  } catch (thrown) {
    if (!(thrown instanceof DOMException && thrown.name === 'AbortError')) throw thrown
  }
}
