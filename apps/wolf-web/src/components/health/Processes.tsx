import { useState } from 'react'
import { Section } from '@/components/health/Gauges'
import type { ProcessLoad, SessionInfo, SessionLoad } from '@/contracts.gen'
import { nameOf, usePeople } from '@/hooks/usePeople'
import { bytes, share } from '@/lib/health/format'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

const ORDERS = ['cpu', 'memory', 'gpu'] as const
// How many rows show until the person asks for every one.
const SHOWN = 10
// The height of a row, which the room of those that left keeps.
const ROW_REM = 2.7
type Order = (typeof ORDERS)[number]

const measure: Record<Order, (load: ProcessLoad) => number> = {
  cpu: ({ cpu }) => cpu,
  memory: ({ memory }) => memory,
  gpu: ({ gpu }) => gpu ?? -1,
}

interface Props {
  loads: ProcessLoad[]
  /** The sessions with processes, which say whose each one is. */
  owned: SessionLoad[]
  count: number
  sessions: SessionInfo[]
  onSelect: (id: string) => void
}

/**
 * The busiest processes of the machine, and whose each one is. Its rows change places every second, so
 * the browser holds on to none of them, which would take the page along, and the list never shrinks.
 */
export function Processes({ loads, owned, count, sessions, onSelect }: Props) {
  const [order, setOrder] = useState<Order>('cpu')
  const [whole, setWhole] = useState(false)
  const [most, setMost] = useState(0)
  const titles = new Map(sessions.map(({ id, title }) => [id, title ?? t('side.session.new')]))
  const { person } = usePeople()
  const others = new Map(
    owned.flatMap(({ session, owner }) => (owner && !titles.has(session) ? [[session, t('health.sessions.other', { name: nameOf(person(owner)) })]] : [])),
  )
  const sorted = [...loads].sort((one, other) => measure[order](other) - measure[order](one))
  const rows = whole ? sorted : sorted.slice(0, SHOWN)
  if (rows.length > most) setMost(rows.length)
  const toggle = () => {
    setWhole(!whole)
    setMost(0)
  }
  return (
    <Section
      title={t('health.processes')}
      className="lg:col-span-3"
      aside={
        <div role="radiogroup" aria-label={t('health.processes.order')} className="flex rounded-lg border bg-background p-0.5">
          {ORDERS.map((each) => (
            <button
              key={each}
              role="radio"
              aria-checked={order === each}
              className={cn(
                'rounded-md px-2 py-0.5 outline-none focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:py-1.5',
                order === each ? 'bg-primary font-medium text-primary-foreground' : 'hover:text-foreground',
              )}
              onClick={() => setOrder(each)}
            >
              {t(`health.${each}`)}
            </button>
          ))}
        </div>
      }
    >
      <div className="overflow-x-auto">
        <table className="w-full min-w-[36rem] text-left text-xs">
          <caption className="sr-only">{t('health.processes.of', { count })}</caption>
          <thead className="text-muted-foreground">
            <tr>
              <th scope="col" className="py-1.5 pr-2 font-medium">{t('health.process')}</th>
              <th scope="col" className="px-2 font-medium">{t('health.owner')}</th>
              <th scope="col" className="px-2 text-right font-medium">{t('health.cpu')}</th>
              <th scope="col" className="px-2 text-right font-medium">{t('health.memory')}</th>
              <th scope="col" className="px-2 text-right font-medium">{t('health.gpu')}</th>
              <th scope="col" className="pl-2 text-right font-medium">PID</th>
            </tr>
          </thead>
          <tbody className="font-mono tabular-nums [overflow-anchor:none]">
            {rows.map((load) => (
              <tr key={load.pid} className="border-t" style={{ height: `${ROW_REM}rem` }}>
                <td className="max-w-0 py-1.5 pr-2" title={load.command}>
                  <span className="block truncate font-sans font-medium">{load.name}</span>
                  <span className="block truncate text-[0.65rem] text-muted-foreground">{load.command}</span>
                </td>
                <td className="w-40 max-w-40 px-2">
                  <Owner load={load} title={load.session ? titles.get(load.session) : undefined} other={load.session ? others.get(load.session) : undefined} onSelect={onSelect} />
                </td>
                <td className="w-16 px-2 text-right">{share(load.cpu)}</td>
                <td className="w-20 px-2 text-right">{bytes(load.memory)}</td>
                <td className="w-14 px-2 text-right text-muted-foreground">{load.gpu === null || load.gpu === undefined ? '—' : share(load.gpu)}</td>
                <td className="w-16 pl-2 text-right text-muted-foreground">{load.pid}</td>
              </tr>
            ))}
            {most > rows.length && (
              <tr aria-hidden style={{ height: `${(most - rows.length) * ROW_REM}rem` }}>
                <td />
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {sorted.length > SHOWN && (
        <button
          aria-expanded={whole}
          className="mt-2 w-full rounded-md py-1.5 text-xs text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
          onClick={toggle}
        >
          {whole ? t('health.processes.fewer') : t('health.processes.all', { count: sorted.length })}
        </button>
      )}
    </Section>
  )
}

interface OwnerProps {
  load: ProcessLoad
  /** The name of its session, when whoever looks sees it; when they do not, whose it is. */
  title?: string
  other?: string
  onSelect: (id: string) => void
}

function Owner({ load, title, other, onSelect }: OwnerProps) {
  const chip = 'inline-block max-w-full truncate rounded-full px-2 py-0.5 font-sans text-[0.7rem]'
  if (load.session && title !== undefined)
    return (
      <button className={cn(chip, 'bg-primary/15 text-primary outline-none hover:bg-primary/25 focus-visible:ring-2 focus-visible:ring-ring')} onClick={() => onSelect(load.session ?? '')}>
        {title}
      </button>
    )
  if (other) return <span className={cn(chip, 'bg-secondary text-muted-foreground')}>{other}</span>
  if (load.session) return <span className={cn(chip, 'bg-destructive/15 text-destructive')}>{t('health.sessions.closed')}</span>
  if (load.wolf) return <span className={cn(chip, 'bg-secondary text-foreground')}>Mr. Wolf</span>
  return <span className="block truncate font-sans text-muted-foreground">{load.user}</span>
}
