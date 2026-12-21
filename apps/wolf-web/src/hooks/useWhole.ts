import { useEffect, useState } from 'react'
import { api } from '@/lib/api'
import type { Work } from '@/lib/transcript'

/**
 * A tool call and its result with all they said. The stream of a chat cuts the long ones: what
 * came is given at once, and what is missing is read when somebody looks.
 */
export function useWhole(session: string, work: Work): { work: Work; missing?: 'coming' | 'failed' } {
  const [read, setRead] = useState<{ of: Work; whole?: Work }>()
  useEffect(() => {
    if (!work.cut) return
    let left = false
    Promise.all(work.cut.map((seq) => api.frame(session, seq))).then(
      (frames) => {
        const whole = { ...work }
        for (const { event } of frames) {
          if (event.type === 'tool.call') whole.call = event
          if (event.type === 'tool.result') whole.result = event
        }
        if (!left) setRead({ of: work, whole })
      },
      () => {
        if (!left) setRead({ of: work })
      },
    )
    return () => {
      left = true
    }
  }, [session, work])
  if (!work.cut) return { work }
  if (read?.of !== work) return { work, missing: 'coming' }
  return read.whole ? { work: read.whole } : { work, missing: 'failed' }
}
