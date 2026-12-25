import { type RefObject, useEffect, useRef } from 'react'

const BAR = 2
const GAP = 2
const LOWEST = 0.08

/** How loud it has been, a bar for each moment, the last one at the right. */
export function Wave({ levelRef }: { levelRef: RefObject<((level: number) => void) | undefined> }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const surface = canvas.current
    const pen = surface?.getContext('2d')
    if (!surface || !pen) return
    const levels: number[] = []
    const draw = () => {
      const { clientWidth: width, clientHeight: height } = surface
      const dots = window.devicePixelRatio
      if (surface.width !== Math.round(width * dots)) {
        surface.width = Math.round(width * dots)
        surface.height = Math.round(height * dots)
      }
      const fits = Math.floor(width / (BAR + GAP))
      levels.splice(0, levels.length - fits)
      pen.setTransform(dots, 0, 0, dots, 0, 0)
      pen.clearRect(0, 0, width, height)
      pen.fillStyle = getComputedStyle(surface).color
      for (let at = 0; at < fits; at++) {
        const tall = Math.max(LOWEST, levels[levels.length - 1 - at] ?? 0) * height
        pen.fillRect(width - (at + 1) * (BAR + GAP), (height - tall) / 2, BAR, tall)
      }
    }
    draw()
    levelRef.current = (level) => {
      levels.push(level)
      draw()
    }
    return () => {
      levelRef.current = undefined
    }
  }, [levelRef])
  return <canvas ref={canvas} aria-hidden className="h-6 min-w-0 flex-1 text-primary" />
}
