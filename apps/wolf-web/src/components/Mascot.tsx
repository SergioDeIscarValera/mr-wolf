import './mascot.css'
import { type RefObject, useEffect, useRef } from 'react'
import { cn } from '@/lib/utils'

export type Mood = 'calling' | 'listening' | 'hearing' | 'thinking' | 'looking' | 'speaking' | 'muted' | 'away'

interface Props {
  mood: Mood
  /** Told how loud it is, whoever speaks: it moves his mouth, his ears and the light behind him. */
  levelRef: RefObject<((level: number) => void) | undefined>
  className?: string
}

/** Mr. Wolf himself, on a job. What he does is what the call does, for whoever only glances at it. */
export function Mascot({ mood, levelRef, className }: Props) {
  const wolf = useRef<SVGSVGElement>(null)
  useEffect(() => {
    let shown = 0
    levelRef.current = (level) => {
      // In few steps: most of the time nobody speaks, and nothing is drawn again.
      const next = Math.round(Math.min(level, 1) * 10) / 10
      if (next === shown) return
      shown = next
      wolf.current?.style.setProperty('--level', `${next}`)
    }
    return () => {
      levelRef.current = undefined
    }
  }, [levelRef])
  return (
    <svg ref={wolf} viewBox="0 0 160 160" aria-hidden data-mood={mood} className={cn('mascot shrink-0', className)}>
      <clipPath id="mascot-seat">
        <path d="M-20-20h200V86h-38a62 62 0 0 1-124 0h-38z" />
      </clipPath>
      <circle className="halo" cx="80" cy="86" r="66" />
      <circle className="disc" cx="80" cy="86" r="62" />
      <g clipPath="url(#mascot-seat)">
        <path className="coat" d="M14 160 24 137 58 119h44l34 18 10 23z" />
        <path className="white" d="M60 116h40l-20 42z" />
        <path className="lapel" d="M58 119 47 128l8 8-6 5 27 19h4zM102 119l11 9-8 8 6 5-27 19h-4z" />
        <path className="red" d="M61 121l15 5v7l-15 6zM99 121l-15 5v7l15 6zM76 124.5h8v10h-8z" />
      </g>
      <g className="head">
        <g className="left ear">
          <path className="fur" d="M35 53 43 13 68 42 58 60z" />
          <path className="shade" d="M42 46 46 25 58 41 53 50z" />
        </g>
        <g className="right ear">
          <path className="fur" d="M125 53 117 13 92 42 102 60z" />
          <path className="shade" d="M118 46 114 25 102 41 107 50z" />
        </g>
        <path
          className="fur"
          d="M36 49 65 41l15-4 15 4 29 8 13 20-16.5 5 5 13.5-19.5 1L94 106H66L53.5 88.5l-19.5-1L39.5 74 23 69z"
        />
        <path
          className="shade"
          d="M23 69l13-20 6 9-2.5 16zM34 87.5 39.5 74l8 5 6 9.5zM137 69l-13-20-6 9 2.5 16zM126 87.5 120.5 74l-8 5-6 9.5z"
        />
        <path className="throat" d="M65 100h30l-4 13-11 6-11-6z" />
        <path className="muzzle jaw" d="M65 104.5l7 5.5 8 2 8-2 7-5.5-3 9-12 7-12-7z" />
        <path className="muzzle" d="M80 62l8 22 17 5-10 18-8 5-7-3-7 3-8-5-10-18 17-5z" />
        <path className="dark" d="M71 97h18l-3.5 6-5.5 4-5.5-4z" />
        <g className="eye">
          <path className="white" d="M49 58l25 10-4.5 9-15-3.5z" />
          <circle className="dark pupil" cx="62.5" cy="69.5" r="4.6" />
        </g>
        <g className="eye">
          <path className="white" d="M111 58 86 68l4.5 9 15-3.5z" />
          <circle className="dark pupil" cx="97.5" cy="69.5" r="4.6" />
        </g>
        <path className="shade left brow" d="M47 52l28 10-1 5-26-9z" />
        <path className="shade right brow" d="M113 52 85 62l1 5 26-9z" />
      </g>
      <g clipPath="url(#mascot-seat)">
        <g className="cup">
          <path className="muzzle" d="M96 116h9a9 9 0 0 1 0 18h-9v-5h8a4 4 0 0 0 0-8h-8z" />
          <path className="white" d="M60 108h39l-3 26a8 8 0 0 1-8 7H71a8 8 0 0 1-8-7z" />
          <path className="red" d="M62 118h35l-.6 5H62.6z" />
          <path className="fur" d="M50 128c0-5 5-8 9-6l10 5c3 2 2 6-1 6l4 1c3 1 2 5-1 5l-2 1c2 2 0 5-3 4l-2 30H42z" />
        </g>
        <g className="sheet">
          <path className="white" d="M48 110l64-5 5 60H52z" />
          <path className="ink" d="M58 119l44-3.5M59 127l45-3.5M60 135l32-2.5" />
          <path className="fur" d="M38 128c0-5 5-7 9-5l9 4c3 2 2 5-1 5l3 2c2 2 0 5-3 4l-3 32H30zM122 124c0-5-5-7-9-5l-9 4c-3 2-2 5 1 5l-3 2c-2 2 0 5 3 4l3 34h22z" />
        </g>
        <g className="phone">
          <path className="red" d="M116 50c8-3 15 0 18 8 4 11 3 27-2 40-3 8-10 11-17 8l-1-9 6-4c4-9 4-19 1-27l-7-2-2-8z" />
          <path className="fur" d="M121 78c-4 1-5 5-2 7l3 2c-3 1-3 5 0 6l2 1c-2 2-1 5 2 6l1 60h24l-4-62c0-12-9-21-19-21z" />
        </g>
      </g>
    </svg>
  )
}
