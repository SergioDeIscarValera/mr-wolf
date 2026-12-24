import type { CSSProperties, ReactNode } from 'react'
import { clamp } from '@/lib/analytics/scale'

export interface Line {
  value: string
  label: string
  colour?: string
}

/** The chart, the frame the readout is placed in. A finger reads it across, and scrolls the page up and down. */
export function Chart({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div data-chart className={`relative touch-pan-y touch-pinch-zoom select-none ${className ?? ''}`}>
      {children}
    </div>
  )
}

/**
 * Over a chart while one of its marks is held: the rest sinks under one veil and the held mark is
 * drawn again above it. One element changes as the pointer moves, not every mark in the chart.
 */
export function Spotlight({ width, height, children }: { width: number; height: number; children: ReactNode }) {
  return (
    <g className="pointer-events-none">
      <rect width={width} height={height} fill="var(--card)" fillOpacity={0.6} />
      {children}
    </g>
  )
}

const NARROW = 520
const FINGER = 18
const TALL = 110

/** Beside what it reads or, where there is no room at its sides, over it and clear of the finger. */
function placed({ x, y }: { x: number; y: number }, width: number): CSSProperties {
  if (width >= NARROW) return { top: Math.max(0, y - 12), ...(x > width / 2 ? { right: width - x + 14 } : { left: x + 14 }) }
  const across = clamp(x, 0, width)
  return {
    left: across,
    maxWidth: width,
    transform: `translateX(${(-100 * across) / width}%)`,
    ...(y > TALL ? { bottom: `calc(100% - ${y - FINGER}px)` } : { top: y + FINGER }),
  }
}

/** Values first, strong; what each is, after. */
export function Readout({ at, width, title, lines }: { at?: { x: number; y: number }; width: number; title: string; lines: Line[] }) {
  if (!at) return null
  return (
    <div
      role="status"
      className="pointer-events-none absolute z-10 min-w-36 rounded-md border bg-popover/95 px-2.5 py-2 text-xs shadow-lg shadow-black/40 backdrop-blur-sm"
      style={placed(at, width)}
    >
      <p className="mb-1 font-mono text-[0.625rem] tracking-wider text-muted-foreground uppercase">{title}</p>
      {lines.map(({ value, label, colour }) => (
        <p key={label} className="flex items-center gap-2 whitespace-nowrap">
          {colour && <span className="h-0.5 w-3 shrink-0 rounded-full" style={{ background: colour }} />}
          <span className="font-semibold text-foreground tabular-nums">{value}</span>
          <span className="truncate text-muted-foreground">{label}</span>
        </p>
      ))}
    </div>
  )
}
