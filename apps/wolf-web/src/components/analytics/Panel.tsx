import { type ReactNode, useCallback, useRef, useState } from 'react'
import { Icon } from '@/components/Icon'
import { Room } from '@/hooks/useWidth'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

export interface Table {
  head: string[]
  rows: (string | number)[][]
}

interface Titled {
  chapter: number
  title: string
  children: ReactNode
}

function Card({ chapter, title, aside, children }: Titled & { aside?: ReactNode }) {
  return (
    <section aria-label={title} className="relative min-w-0 rounded-xl border bg-card p-4 sm:p-5">
      <header className="mb-3 flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <p className="font-mono text-[0.625rem] tracking-[0.3em] text-destructive uppercase">
            {t('analytics.chapter', { number: String(chapter).padStart(2, '0') })}
          </p>
          <h3 className="title-card mt-1 text-lg sm:text-xl">{title}</h3>
        </div>
        {aside}
      </header>
      {children}
    </section>
  )
}

/**
 * A chart drawn where it is scrolled to, and drawn again only while in sight: out of it, it keeps
 * what it last showed. Until the first time its card holds its place, so a page of them costs what
 * the ones on screen do, and each comes in where a person sees it do so.
 */
export function Reveal({ chapter, title, children }: Titled) {
  const [seen, setSeen] = useState(false)
  const [width, setWidth] = useState(0)
  const [drawn, setDrawn] = useState<ReactNode>(null)
  const room = useRef<HTMLDivElement>(null)
  const place = useCallback((element: HTMLDivElement | null) => {
    if (!element) return
    const observer = new IntersectionObserver(([{ isIntersecting }]) => {
      setSeen(isIntersecting)
      if (isIntersecting && room.current) setWidth(Math.round(room.current.getBoundingClientRect().width))
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  if (seen && drawn !== children) setDrawn(children)
  return (
    <div ref={place} className="min-w-0 *:h-full">
      {width ? (
        <Room value={width}>{drawn}</Room>
      ) : (
        <Card chapter={chapter} title={title}>
          <div ref={room} className="h-96" />
        </Card>
      )}
    </div>
  )
}

interface Props extends Titled {
  /** The same numbers as the chart, readable without a pointer or without colour. */
  table: Table
}

/** A chart under a title card, with its numbers as a table one press away. */
export function Panel({ chapter, title, table, children }: Props) {
  const [tabled, setTabled] = useState(false)
  return (
    <Card
      chapter={chapter}
      title={title}
      aside={
        <button
          aria-pressed={tabled}
          title={t(tabled ? 'analytics.chart' : 'analytics.table')}
          aria-label={t(tabled ? 'analytics.chart.of' : 'analytics.table.of', { title })}
          className="grid size-8 shrink-0 place-items-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
          onClick={() => setTabled(!tabled)}
        >
          <Icon name={tabled ? 'monitoring' : 'table'} className="text-[1.125rem]!" />
        </button>
      }
    >
      {tabled ? <Tabled {...table} /> : children}
    </Card>
  )
}

function Tabled({ head, rows }: Table) {
  return (
    <div className="max-h-96 overflow-auto rounded-md border">
      <table className="w-full text-left text-xs">
        <thead className="sticky top-0 bg-card text-muted-foreground">
          <tr>
            {head.map((name) => (
              <th key={name} scope="col" className="px-2 py-1.5 font-medium">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="tabular-nums">
          {rows.map((row, index) => (
            <tr key={index} className="border-t">
              {row.map((cell, column) => (
                <td key={column} className={cn('px-2 py-1', typeof cell === 'number' && 'text-right')}>
                  {typeof cell === 'number' ? cell.toLocaleString() : cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length === 0 && <p className="p-3 text-xs text-muted-foreground">{t('analytics.empty')}</p>}
    </div>
  )
}

export function Empty() {
  return <p className="py-10 text-center text-xs text-muted-foreground">{t('analytics.empty')}</p>
}

/** What each colour stands for, as a line of keys above the chart. */
export function Legend({ items, shape = 'box' }: { items: { label: string; colour: string }[]; shape?: 'box' | 'line' }) {
  return (
    <ul className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
      {items.map(({ label, colour }) => (
        <li key={label} className="flex items-center gap-1.5">
          <span className={shape === 'box' ? 'size-2.5 rounded-[3px]' : 'h-0.5 w-3.5 rounded-full'} style={{ background: colour }} />
          {label}
        </li>
      ))}
    </ul>
  )
}
