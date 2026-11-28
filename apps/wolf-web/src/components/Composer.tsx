import { type KeyboardEvent, type ReactNode, useState } from 'react'
import { Icon } from '@/components/Icon'
import { Button } from '@/components/ui/button'

interface Props {
  busy: boolean
  /** What sits beside the send button: the settings of the session. */
  controls?: ReactNode
  onPrompt: (text: string) => void
  onStop: () => void
}

export function Composer({ busy, controls, onPrompt, onStop }: Props) {
  const [text, setText] = useState('')

  const submit = () => {
    if (busy || !text.trim()) return
    onPrompt(text.trim())
    setText('')
  }
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      submit()
    }
  }

  return (
    <div className="rounded-xl border border-input bg-card transition-colors focus-within:border-ring/60">
      <textarea
        autoFocus
        aria-label="Message"
        placeholder={busy ? 'Working on it. Stop it to send something else.' : "What's the job?"}
        rows={1}
        className="field-sizing-content block max-h-48 min-h-10 w-full resize-none bg-transparent px-3.5 pt-3 text-base leading-relaxed md:text-sm outline-none placeholder:text-muted-foreground"
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={onKeyDown}
      />
      <div className="flex items-center justify-between py-2 pr-2 pl-3.5">
        {controls ?? (
          <span className="text-xs text-muted-foreground">Enter to send, Shift + Enter for a new line</span>
        )}
        {busy ? (
          <Button size="icon-sm" variant="destructive" aria-label="Stop" onClick={onStop}>
            <Icon name="stop" className="text-[1.125rem]!" />
          </Button>
        ) : (
          <Button size="icon-sm" aria-label="Send" disabled={!text.trim()} onClick={submit}>
            <Icon name="arrow_upward" className="text-[1.125rem]!" />
          </Button>
        )}
      </div>
    </div>
  )
}
