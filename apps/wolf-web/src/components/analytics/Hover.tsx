import type { ReactNode } from 'react'

export interface Line {
  value: string
  label: string
  colour?: string
}

/** The chart, the frame the readout is placed in. */
export function Chart({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div data-chart className={`relative select-none ${className ?? ''}`}>
      {children}
    </div>
  )
}

/** Values first, strong; what each is, after. Kept inside the chart on whichever side has room. */
export function Readout({ at, width, title, lines }: { at?: { x: number; y: number }; width: number; title: string; lines: Line[] }) {
  if (!at) return null
  const left = at.x > width / 2
  return (
    <div
      role="status"
      className="pointer-events-none absolute z-10 min-w-36 rounded-md border bg-popover/95 px-2.5 py-2 text-xs shadow-lg shadow-black/40 backdrop-blur-sm"
      style={{
        top: Math.max(0, at.y - 12),
        ...(left ? { right: width - at.x + 14 } : { left: at.x + 14 }),
      }}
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
