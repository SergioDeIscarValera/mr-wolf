import { Icon } from '@/components/Icon'
import { Spark } from '@/components/health/Gauges'
import type { MachineReading } from '@/contracts.gen'
import { WINDOW } from '@/hooks/useMachine'
import { TONES } from '@/lib/health/format'
import type { Measures } from '@/lib/health/measures'
import { vitals } from '@/lib/health/vitals'
import { cn } from '@/lib/utils'

/** The machine at a glance: each measure now, over the line of its last minute. */
export function Vitals({ reading, history }: { reading: MachineReading; history: Measures[] }) {
  return (
    <ul className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
      {vitals(reading, history).map(({ measure, icon, label, value, detail, tone, line, top }) => (
        <li key={measure} className="min-w-0 rounded-xl border bg-card p-3 contain-content">
          <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <Icon name={icon} className="text-[0.95rem]!" />
            {label}
          </p>
          <p className={cn('mt-1 truncate font-mono text-xl font-semibold tabular-nums', TONES[tone].text)}>{value}</p>
          <p className="truncate text-[0.7rem] text-muted-foreground" title={detail}>
            {detail}
          </p>
          <Spark values={line} slots={WINDOW} top={top} colour={TONES[tone].stroke} />
        </li>
      ))}
    </ul>
  )
}
