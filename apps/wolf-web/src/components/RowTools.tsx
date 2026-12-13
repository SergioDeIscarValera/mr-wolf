import { type ReactNode, useState } from 'react'
import { More } from '@/components/More'
import { Pin } from '@/components/Pin'
import { cn } from '@/lib/utils'

interface Props {
  pin?: { pinned: boolean; name: string; onToggle: () => void }
  /** At hand on every row. */
  children: ReactNode
  /** Under a finger they wait behind a More button named `label`, and come out on the side of the name. */
  more?: { label: string; tools: ReactNode }
}

/**
 * The buttons at the end of a row: shown under the pointer or the focus. Under a finger they
 * stay, with More last, where it is pressed again, or one of the rest used, to put the rest away.
 */
export function RowTools({ pin, children, more }: Props) {
  const [out, setOut] = useState(false)
  return (
    <>
      <span data-out={out || undefined} className="mr-0.5 hidden min-w-0 gap-0.5 group-hover:flex group-focus-within:flex pointer-coarse:order-last pointer-coarse:flex">
        {more && (
          // A tool used puts the rest away, and the name of the row comes back to read.
          <span className={cn('contents', !out && 'pointer-coarse:hidden')} onClick={() => setOut(false)}>
            {more.tools}
          </span>
        )}
        {children}
        {more && <More label={more.label} open={out} onToggle={() => setOut(!out)} />}
      </span>
      {pin && <Pin {...pin} className={cn('ml-auto', !out && !pin.pinned && 'pointer-coarse:hidden')} />}
    </>
  )
}
