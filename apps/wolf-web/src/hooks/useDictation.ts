import { useEffect, useRef, useState } from 'react'
import { hush } from '@/lib/speech/speak'
import { type Dictation, dictate, type Failure } from '@/lib/voice/dictate'

export type Phase = 'idle' | 'opening' | 'listening' | 'finishing'

const QUIET = { phase: 'idle' as Phase, said: '', failed: undefined as Failure | undefined }

/**
 * What the person says, as text while they say it. `onSaid` gets it once, when it is whole, or as
 * far as it got when it could not go on; `send` says whether they asked for it to go at once.
 */
export function useDictation(onSaid: (said: string, send: boolean) => void) {
  const [state, setState] = useState(QUIET)
  const running = useRef<Dictation>(undefined)
  const sending = useRef(false)
  const levelRef = useRef<(level: number) => void>(undefined)
  const tell = useRef(onSaid)
  useEffect(() => {
    tell.current = onSaid
  })
  useEffect(() => () => running.current?.cancel(), [])

  const change = (part: Partial<typeof QUIET>) => setState((now) => ({ ...now, ...part }))
  const start = () => {
    let heard = ''
    hush()
    sending.current = false
    setState({ ...QUIET, phase: 'opening' })
    running.current = dictate({
      onOpen: () => change({ phase: 'listening' }),
      onLevel: (level) => levelRef.current?.(level),
      onText: (said) => change({ said: (heard = said) }),
      onDone: (said) => {
        setState(QUIET)
        tell.current(said, sending.current)
      },
      onFail: (failed) => {
        setState({ ...QUIET, failed })
        tell.current(heard, false)
      },
    })
  }
  const finish = (send: boolean) => {
    sending.current = send
    change({ phase: 'finishing' })
    running.current?.finish()
  }
  const cancel = () => {
    running.current?.cancel()
    setState(QUIET)
  }
  return { ...state, levelRef, start, finish, cancel }
}
