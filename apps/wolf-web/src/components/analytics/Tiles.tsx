import { memo, useEffect, useRef, useState } from 'react'
import type { Analytics } from '@/contracts.gen'
import { compact, percent, whole } from '@/lib/analytics/format'
import { type Point, band, smooth } from '@/lib/analytics/geometry'
import { linear } from '@/lib/analytics/scale'
import { dayOf, tokenSum } from '@/lib/analytics/slice'
import { totals } from '@/lib/analytics/totals'
import { t } from '@/lib/i18n'
import { lasted } from '@/lib/time'

interface Tile {
  label: string
  value: number
  shown: (value: number) => string
  detail: string
  /** The same measure, day by day across the range. */
  days: number[]
}

/** The headline numbers of the range, each over the line of how it got there. */
export const Tiles = memo(function Tiles({ data, days }: { data: Analytics; days: number[] }) {
  const index = new Map(days.map((day, at) => [day, at]))
  const perDay = <T,>(rows: T[], at: (row: T) => number, value: (row: T) => number) => {
    const line = new Array<number>(days.length).fill(0)
    for (const row of rows) {
      const slot = index.get(dayOf(at(row)))
      if (slot !== undefined) line[slot] += value(row)
    }
    return line
  }
  const total = totals(data)
  const wolf = data.commits.filter(({ wolf }) => wolf)
  const tiles: Tile[] = [
    {
      label: t('analytics.tile.tokens'),
      value: total.tokens,
      shown: compact,
      detail: t('analytics.tile.tokens.detail', { share: percent(total.tokens ? total.cached / total.tokens : 0) }),
      days: perDay(data.tokens, ({ hour }) => hour, ({ tokens }) => tokenSum(tokens)),
    },
    {
      label: t('analytics.tile.turns'),
      value: total.turns,
      shown: whole,
      detail: t('analytics.tile.turns.detail', { share: percent(total.turns ? total.completed / total.turns : 0) }),
      days: perDay(data.turns, ({ at }) => at, () => 1),
    },
    {
      label: t('analytics.tile.time'),
      value: total.seconds,
      shown: lasted,
      detail: t('analytics.tile.time.detail', { sessions: whole(total.sessions) }),
      days: perDay(data.turns, ({ at }) => at, ({ seconds }) => seconds),
    },
    {
      label: t('analytics.tile.commits'),
      value: total.commits,
      shown: whole,
      detail: t('analytics.tile.commits.detail', { added: compact(total.added), removed: compact(total.removed) }),
      days: perDay(wolf, ({ hour }) => hour, ({ commits }) => commits),
    },
    {
      label: t('analytics.tile.pulls'),
      value: total.pulls,
      shown: whole,
      detail: t('analytics.tile.pulls.detail', { count: total.repositories }),
      days: perDay(data.pulls, ({ at }) => at, () => 1),
    },
    {
      label: t('analytics.tile.files'),
      value: total.files,
      shown: whole,
      detail: t('analytics.tile.files.detail', { count: total.extensions }),
      days: perDay(data.files, ({ hour }) => hour, ({ written, edited }) => written + edited),
    },
  ]
  return (
    <ul className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
      {tiles.map((tile) => (
        <TileCard key={tile.label} {...tile} />
      ))}
    </ul>
  )
})

function TileCard({ label, value, shown, detail, days }: Tile) {
  return (
    <li className="@container relative overflow-hidden rounded-xl border bg-card px-4 pt-3 pb-12">
      <p className="font-mono text-[0.625rem] tracking-[0.2em] text-muted-foreground uppercase">{label}</p>
      <p className="mt-1 text-[min(1.75rem,20cqw)] leading-9 font-semibold tracking-tight whitespace-nowrap text-foreground" aria-label={shown(value)}>
        <Counted value={value} shown={shown} />
      </p>
      <p className="mt-0.5 truncate text-xs text-muted-foreground" title={detail}>
        {detail}
      </p>
      <Spark days={days} />
    </li>
  )
}

const SPARK = { width: 200, height: 40 }

function Spark({ days }: { days: number[] }) {
  if (days.length < 2) return null
  const top = Math.max(...days, 1)
  const x = linear([0, days.length - 1], [0, SPARK.width])
  const y = linear([0, top], [SPARK.height - 1, 6])
  const line: Point[] = days.map((value, index) => [x(index), y(value)])
  const floor: Point[] = days.map((_, index) => [x(index), SPARK.height])
  return (
    <div className="draw absolute inset-x-0 bottom-0 h-10">
      <svg aria-hidden viewBox={`0 0 ${SPARK.width} ${SPARK.height}`} preserveAspectRatio="none" className="size-full">
        <path d={band(line, floor)} fill="var(--primary)" opacity="0.12" />
        <path d={smooth(line)} fill="none" stroke="var(--primary)" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
      </svg>
    </div>
  )
}

const COUNT_MS = 900

/** The number running up to its value when it first shows or changes, as a meter settles. It is drawn
 * each frame, so it is all that is. */
function Counted({ value: target, shown: written }: Pick<Tile, 'value' | 'shown'>) {
  const [still] = useState(() => matchMedia('(prefers-reduced-motion: reduce)').matches)
  const [shown, setShown] = useState(target)
  const from = useRef(0)
  useEffect(() => {
    if (still) return
    const start = performance.now()
    const origin = from.current
    let frame = requestAnimationFrame(function step(now) {
      const done = Math.min(1, (now - start) / COUNT_MS)
      setShown(origin + (target - origin) * (1 - (1 - done) ** 4))
      if (done < 1) frame = requestAnimationFrame(step)
    })
    from.current = target
    return () => cancelAnimationFrame(frame)
  }, [target, still])
  return written(still ? target : shown)
}
