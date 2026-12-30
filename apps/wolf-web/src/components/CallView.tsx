import { useEffect, useState, useSyncExternalStore } from 'react'
import { CallLock } from '@/components/CallLock'
import { Elapsed } from '@/components/Elapsed'
import { Icon } from '@/components/Icon'
import { Mascot, type Mood } from '@/components/Mascot'
import { SessionLink } from '@/components/SessionLink'
import { Button } from '@/components/ui/button'
import { Wave } from '@/components/Wave'
import type { SessionInfo } from '@/contracts.gen'
import type { Call, Shown } from '@/lib/call/dial'
import { THINKING } from '@/lib/call/talk'
import { said, t } from '@/lib/i18n'
import { lasted } from '@/lib/time'
import { cn } from '@/lib/utils'

interface Props {
  call: Call
  sessions: SessionInfo[]
  /** Put away in a strip, for the page to be read while the call goes on. */
  folded: boolean
  onFold: (folded: boolean) => void
  onSelect: (id: string) => void
  onClose: () => void
}

/** A call, from when it is dialled until it is put away. */
export function CallView({ call, sessions, folded, onFold, onSelect, onClose }: Props) {
  const shown = useSyncExternalStore(call.subscribe, call.shown)
  const [locked, setLocked] = useState(false)
  const over = shown.phase === 'over'
  const goodbye = shown.ended === 'said'
  useEffect(() => {
    if (goodbye) onClose()
  }, [goodbye, onClose])
  const name = call.project ?? t('call.wolf')
  const status = (
    <span role="status" className={cn('truncate', over || shown.phase === 'away' ? 'text-destructive' : 'text-muted-foreground')}>
      {doing(shown)}
    </span>
  )

  if (locked && !over)
    return (
      <CallLock label={t('call.with', { name })} onUnlock={() => setLocked(false)}>
        <span className="max-w-full truncate text-xl">{name}</span>
        {status}
        <Lasting {...shown} />
      </CallLock>
    )
  if (folded)
    return (
      <section aria-label={t('call.with', { name })} className="flex h-12 shrink-0 items-center gap-2 border-b bg-card px-2 sm:px-4">
        <button
          aria-label={t('call.unfold')}
          title={t('call.unfold')}
          className="flex min-w-0 items-center gap-2 rounded-md px-1 py-1.5 text-left outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring max-sm:flex-1"
          onClick={() => onFold(false)}
        >
          <Icon name="phone_in_talk" className="text-[1.125rem]! text-primary" />
          <span className="truncate font-medium">{name}</span>
          <Lasting {...shown} />
        </button>
        <span className="hidden min-w-0 flex-1 items-center gap-3 sm:flex">
          {status}
          {!over && <Wave levelRef={call.level} className={cn(!shown.speaking && 'text-foreground/70')} />}
        </span>
        <Controls call={call} shown={shown} onClose={onClose} />
      </section>
    )
  return (
    <section
      aria-label={t('call.with', { name })}
      className="absolute inset-0 z-20 flex flex-col bg-card md:inset-auto md:top-4 md:right-4 md:h-[min(34rem,calc(100%-2rem))] md:w-90 md:rounded-xl md:border md:shadow-2xl"
    >
      <header className="flex items-start gap-2 p-4 pb-3">
        <Icon name={call.project === null ? 'phone_in_talk' : 'folder'} className="mt-0.5 text-[1.25rem]! text-primary" />
        <div className="flex min-w-0 flex-1 flex-col">
          <h2 className="truncate text-base leading-6 font-medium">{name}</h2>
          {status}
        </div>
        <Lasting {...shown} />
        <Button size="icon" variant="ghost" title={t('call.fold')} aria-label={t('call.fold')} className="-mt-1 -mr-1" onClick={() => onFold(true)}>
          <Icon name="collapse_content" className="text-[1.125rem]!" />
        </Button>
      </header>
      <Mascot mood={moodOf(shown)} levelRef={call.level} className="mx-auto my-2 h-[min(11rem,24vh)] md:h-32" />
      {/* Upside down, it stays at its end by itself as more is said. */}
      <div className="flex min-h-0 flex-1 flex-col-reverse overflow-y-auto px-4">
        <ol aria-label={t('call.said')} className="flex flex-col gap-3 py-2">
          {shown.lines.map((line, at) => (
            <li key={at} className={cn('leading-relaxed wrap-anywhere', 'by' in line && line.by === 'me' && mine)}>
              {'by' in line ? line.text : <Acted {...line} sessions={sessions} onSelect={onSelect} />}
            </li>
          ))}
          {shown.hearing && <li className={cn(mine, 'leading-relaxed wrap-anywhere text-muted-foreground')}>{shown.hearing}</li>}
          {shown.doing && !shown.speaking && !shown.hearing && <Working />}
        </ol>
      </div>
      <footer className="flex flex-col items-center gap-4 p-4 pb-[max(1.25rem,env(safe-area-inset-bottom))]">
        <Controls call={call} shown={shown} onClose={onClose} onLock={() => setLocked(true)} />
      </footer>
    </section>
  )
}

/** Where his answer is to come. What he does is told in words at the head of the call. */
function Working() {
  return (
    <li aria-hidden className="flex h-6 items-center gap-1.5">
      {[0, 1, 2].map((at) => (
        <span key={at} className="size-2 animate-pulse rounded-full bg-primary" style={{ animationDuration: '1.2s', animationDelay: `${at * 0.2}s` }} />
      ))}
    </li>
  )
}

const mine = 'max-w-[85%] self-end rounded-xl rounded-br-sm bg-secondary px-3 py-1.5'

const on = 'bg-foreground text-background hover:bg-foreground/80'

/** What goes on now, in a few words. */
function doing({ phase, ended, speaking, hearing, muted, doing }: Shown): string {
  if (ended) return t(`call.ended.${ended}`)
  if (phase !== 'open') return t(`call.${phase as 'calling' | 'away'}`)
  if (speaking) return t('call.speaking')
  if (hearing) return t('voice.listening')
  if (doing) return said(`call.doing.${doing}`) ?? t('call.doing.thinking')
  return t(muted ? 'call.muted' : 'voice.listening')
}

function moodOf({ phase, speaking, hearing, muted, doing }: Shown): Mood {
  if (phase === 'calling') return 'calling'
  if (phase !== 'open') return 'away'
  if (speaking) return 'speaking'
  if (hearing) return 'hearing'
  if (doing) return doing === THINKING ? 'thinking' : 'looking'
  return muted ? 'muted' : 'listening'
}

function Lasting({ since, until }: Shown) {
  if (since === undefined) return null
  return (
    <span className="shrink-0 text-xs leading-6 text-muted-foreground">
      {until === undefined ? <Elapsed since={since} /> : lasted(until - since)}
    </span>
  )
}

function Acted({ session, title, started, sessions, onSelect }: Extract<Shown['lines'][number], { session: string }> & Pick<Props, 'sessions' | 'onSelect'>) {
  const known = sessions.find(({ id }) => id === session)
  return (
    <div className="flex flex-col rounded-lg border p-1">
      <span className="px-2 pt-1 text-xs text-muted-foreground">{t(started ? 'call.started' : 'call.messaged')}</span>
      {known ? <SessionLink session={known} selected={false} onSelect={() => onSelect(session)} /> : <span className="truncate px-2 py-1.5">{title}</span>}
    </div>
  )
}

function Controls({ call, shown, onClose, onLock }: { call: Call; shown: Shown; onClose: () => void; onLock?: () => void }) {
  const large = !!onLock
  const { muted, loud, phase } = shown
  const round = large ? 'size-14 rounded-full' : 'size-9 rounded-full'
  const symbol = large ? 'text-[1.5rem]!' : 'text-[1.125rem]!'
  if (phase === 'over')
    return (
      <Button variant="secondary" className={cn(large && 'h-10 px-5')} onClick={onClose}>
        {t('call.close')}
      </Button>
    )
  return (
    <div className={cn('flex shrink-0 items-center', large ? 'gap-6 pointer-coarse:gap-4' : 'gap-2')}>
      {large && loud !== undefined && (
        <Button
          variant="secondary"
          aria-pressed={loud}
          title={t('call.loud')}
          aria-label={t('call.loud')}
          className={cn(round, loud && on)}
          onClick={() => call.speakLoud(!loud)}
        >
          <Icon name="volume_up" className={symbol} />
        </Button>
      )}
      <Button
        variant="secondary"
        aria-pressed={muted}
        title={t('call.mute')}
        aria-label={t('call.mute')}
        className={cn(round, muted && on)}
        onClick={() => call.mute(!muted)}
      >
        <Icon name={muted ? 'mic_off' : 'mic'} className={symbol} />
      </Button>
      {large && (
        <Button
          variant="secondary"
          title={t('call.lock')}
          aria-label={t('call.lock')}
          className={cn(round, 'hidden pointer-coarse:inline-flex')}
          onClick={onLock}
        >
          <Icon name="lock" className={symbol} />
        </Button>
      )}
      <Button
        title={t('call.hang')}
        aria-label={t('call.hang')}
        className={cn(round, 'bg-blood text-white hover:bg-blood/80')}
        onClick={call.hangUp}
      >
        <Icon name="call_end" className={symbol} />
      </Button>
    </div>
  )
}
