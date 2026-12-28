import { useCallback, useState } from 'react'
import { pictureOf } from '@/lib/picture'

/**
 * A canvas that `draw` fills, and what it shows as a file once there is one. The canvas itself is
 * what is looked at: an image of the file would stay in the memory of the browser, 13 MB each time.
 */
export function usePicture(draw: (canvas: HTMLCanvasElement) => Promise<void>) {
  const [picture, setPicture] = useState<Blob>()
  const [failed, setFailed] = useState(false)
  const canvas = useCallback(
    (surface: HTMLCanvasElement) => {
      let left = false
      setPicture(undefined)
      draw(surface)
        .then(() => pictureOf(surface))
        .then(
          (made) => !left && setPicture(made),
          () => !left && setFailed(true),
        )
      return () => {
        left = true
      }
    },
    [draw],
  )
  return { canvas, picture, failed }
}
