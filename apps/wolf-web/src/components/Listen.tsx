import { type RefObject, useEffect, useRef, useState } from 'react'
import { Icon } from '@/components/Icon'
import { Spinner } from '@/components/Spinner'
import { t } from '@/lib/i18n'
import { languageOf, piecesOf } from '@/lib/speech/pieces'
import { type Phase, speak, type Speaking, wake } from '@/lib/speech/speak'
import { cn } from '@/lib/utils'

type State = Phase | 'silent' | 'failed'

const button =
  'inline-flex h-7 min-w-7 items-center justify-center gap-1.5 rounded-full px-1.5 outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:h-9 pointer-coarse:min-w-9'

interface Props {
  to: RefObject<HTMLElement | null>
  /** What is being said goes on, with its controls, though it is no longer offered. */
  offered?: boolean
}

/** Says a message aloud: one button, and while it speaks, what pauses it, stops it and tells how far it got. */
export function Listen({ to, offered }: Props) {
  const [state, setState] = useState<State>('silent')
  const speaking = useRef<Speaking>(undefined)
  const bar = useRef<HTMLSpanElement>(null)
  useEffect(() => () => speaking.current?.stop(), [])

  const start = () => {
    const pieces = piecesOf(to.current!)
    if (pieces.length === 0) return
    setState('loading')
    speaking.current = speak(pieces, languageOf(pieces.join(' ')), {
      onPhase: setState,
      onProgress: (share) => bar.current?.style.setProperty('scale', `${share} 1`),
      onEnd: () => setState('silent'),
      onFail: () => setState('failed'),
    })
  }

  if (state === 'silent' || state === 'failed')
    return offered && (
      <div className="mt-1 -mb-2 -ml-1.5 flex items-center gap-1 text-xs text-muted-foreground">
        <button
          className={cn(button, 'group/listen')}
          aria-label={t('speech.listen')}
          onPointerEnter={wake}
          onClick={start}
        >
          <Icon name="volume_up" className="text-[1.125rem]!" />
          <span className="hidden pr-1 group-hover/listen:inline group-focus-visible/listen:inline">
            {t('speech.listen')}
          </span>
        </button>
        {state === 'failed' && (
          <span role="alert" className="text-destructive">
            {t('speech.failed')}
          </span>
        )}
      </div>
    )

  const toggle = t(state === 'paused' ? 'speech.resume' : 'speech.pause')
  return (
    <div
      role="group"
      aria-label={t('speech.speaking')}
      className="mt-1 -mb-2 -ml-1.5 flex w-fit items-center gap-1 rounded-full bg-primary/10 pr-0.5 text-primary"
    >
      <button className={button} aria-label={toggle} title={toggle} onClick={() => speaking.current?.toggle()}>
        {state === 'loading' ? (
          <Spinner className="size-4" />
        ) : (
          <Icon name={state === 'paused' ? 'play_arrow' : 'pause'} className="text-[1.125rem]!" />
        )}
      </button>
      <span className="h-1 w-32 overflow-hidden rounded-full bg-primary/20">
        <span ref={bar} className="block size-full origin-left scale-x-0 rounded-full bg-primary" />
      </span>
      <button className={button} aria-label={t('speech.stop')} title={t('speech.stop')} onClick={() => speaking.current?.stop()}>
        <Icon name="close" className="text-[1rem]!" />
      </button>
    </div>
  )
}
