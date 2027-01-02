import { useEffect, useEffectEvent, useMemo, useRef, useState } from 'react'
import { Chat } from '@/components/Chat'
import { Auto } from '@/components/control/Auto'
import { Card } from '@/components/control/Card'
import { Deck } from '@/components/control/Deck'
import { Next } from '@/components/control/Next'
import { Picker } from '@/components/control/Picker'
import { Pulse } from '@/components/control/Pulse'
import { Icon } from '@/components/Icon'
import { RowButton } from '@/components/RowButton'
import { Button } from '@/components/ui/button'
import type { Options, Project, SessionChange, SessionInfo } from '@/contracts.gen'
import { useControlled } from '@/hooks/useControlled'
import { useDigits } from '@/hooks/useDigits'
import { onPhone } from '@/hooks/useFocus'
import { useSaid } from '@/hooks/useSaid'
import { useShape } from '@/hooks/useShape'
import { useStored } from '@/hooks/useStored'
import { atWork } from '@/lib/atWork'
import { takesOver } from '@/lib/control'
import type { Conversations } from '@/lib/conversations'
import { t } from '@/lib/i18n'
import { isBeside, shapeOf } from '@/lib/shape'

// What the person just sent is seen to leave before another session takes its place.
const SETTLE_MS = 900

interface Props {
  projects: Project[]
  /** Every open session, the last one touched first. */
  sessions: SessionInfo[]
  options?: Options
  conversations: Conversations
  onSelect: (id: string) => void
  onChange: (id: string, change: SessionChange) => void
  onHealth: () => void
  /** The page has the whole screen of a phone. */
  focused: boolean
  onFocus: (on: boolean) => void
}

/** The sessions a person follows at once, whatever their project: the chat of one, and how each of them goes. */
export function ControlView({ projects, sessions, options, conversations, onSelect, onChange, onHealth, focused, onFocus }: Props) {
  const open = useMemo(() => atWork(projects, sessions), [projects, sessions])
  const { controlled, shown, show, toggle } = useControlled(open)
  const said = useSaid()
  const [page, shape] = useShape(shapeOf)
  const beside = isBeside(shape)
  const [picking, setPicking] = useState(false)
  const [following, setFollowing] = useStored('wolf.control.follow', false)
  // Whether the chat that comes up takes the keyboard: not from whoever has it somewhere else.
  const [writes, setWrites] = useState(false)
  const stage = useRef<HTMLDivElement>(null)
  const bring = (id: string, writing: boolean) => {
    if (!shown || id === shown.id) return
    setWrites(writing)
    show(id)
  }

  const over = following && shown ? takesOver(controlled, shown) : undefined
  const follow = useEffectEvent((id: string) => {
    if (stage.current?.querySelector('textarea')?.value) return
    bring(id, stage.current?.contains(document.activeElement) ?? false)
  })
  useEffect(() => {
    if (!over) return
    // Again and again: whoever is writing is left alone, and followed once the message is gone.
    const settling = setInterval(() => follow(over), SETTLE_MS)
    return () => clearInterval(settling)
  }, [over])
  useDigits((digit) => {
    const asked = controlled.at(digit - 1)
    if (asked) bring(asked.id, false)
  })

  const picker = picking && <Picker sessions={open} picked={controlled} onToggle={toggle} onClose={() => setPicking(false)} />
  if (!shown)
    return (
      <main aria-label={t('control.title')} className="min-w-0 flex-1 overflow-y-auto">
        <div className="mx-auto mt-[18vh] max-w-sm space-y-4 p-4 text-center">
          <p className="text-base">{t('control.empty')}</p>
          <Button size="sm" onClick={() => setPicking(true)}>
            <Icon name="add" className="text-[1rem]!" />
            {t('control.add')}
          </Button>
        </div>
        {picker}
      </main>
    )
  const title = shown.title ?? t('side.session.new')
  // It comes and goes, so it stands where nothing moves when it does.
  const next = <Next sessions={controlled} shown={shown.id} onNext={(id) => bring(id, true)} />
  const health = <Pulse sessions={sessions} onOpen={onHealth} />
  const whole = onPhone() && (
    <RowButton
      label={t(focused ? 'control.focus.leave' : 'control.focus')}
      hint={t(focused ? 'control.focus.leave' : 'control.focus')}
      icon={focused ? 'fullscreen_exit' : 'fullscreen'}
      large
      onClick={() => onFocus(!focused)}
    />
  )
  const auto = <Auto on={following} onToggle={() => setFollowing((on) => !on)} />
  return (
    <main ref={page} aria-label={t('control.title')} data-beside={beside || undefined} data-wide={shape === 'wide' || undefined} className="group/control min-w-0 flex-1">
      <div className="flex size-full flex-col-reverse group-data-beside/control:flex-row">
        <div
          ref={stage}
          className="flex min-h-0 min-w-0 flex-1 group-data-beside/control:border-r group-data-wide/control:basis-1/2"
        >
          <Chat
            key={shown.id}
            session={shown}
            options={options}
            conversations={conversations}
            unasked={!writes}
            tools={
              <>
                {!beside && health}
                {!beside && auto}
                <RowButton label={t('control.open.of', { title })} hint={t('control.open')} icon="arrow_outward" onClick={() => onSelect(shown.id)} />
                {!beside && whole}
              </>
            }
            onChange={onChange}
          />
        </div>
        <Deck
          shape={shape}
          next={next}
          header={
            <>
              {health}
              {next}
              {auto}
              {whole}
            </>
          }
        >
          {controlled.map((session, index) => (
            <Card
              key={session.id}
              session={session}
              said={said.get(session.id)}
              place={index + 1}
              shown={session.id === shown.id}
              onShow={(id) => bring(id, true)}
              onRemove={toggle}
            />
          ))}
          <li className="flex shrink-0">
            <button
              aria-label={t('control.add')}
              title={t('control.add')}
              className="grid min-w-9 flex-1 place-items-center rounded-lg border border-dashed text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
              onClick={() => setPicking(true)}
            >
              <Icon name="add" className="text-[1.125rem]!" />
            </button>
          </li>
        </Deck>
      </div>
      {picker}
    </main>
  )
}
