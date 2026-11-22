import { type KeyboardEvent, useState } from 'react'
import { Icon } from '@/components/Icon'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'

interface Props {
  busy: boolean
  onPrompt: (text: string) => void
  onStop: () => void
}

export function Composer({ busy, onPrompt, onStop }: Props) {
  const [text, setText] = useState('')

  const submit = () => {
    if (busy || !text.trim()) return
    onPrompt(text.trim())
    setText('')
  }
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      submit()
    }
  }

  return (
    <div className="flex items-end gap-2 border-t p-3">
      <Textarea
        aria-label="Message"
        placeholder="What's the job?"
        className="max-h-48 min-h-9 resize-none"
        rows={1}
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={onKeyDown}
      />
      {busy ? (
        <Button size="icon-lg" variant="destructive" aria-label="Stop" onClick={onStop}>
          <Icon name="stop" />
        </Button>
      ) : (
        <Button size="icon-lg" aria-label="Send" disabled={!text.trim()} onClick={submit}>
          <Icon name="arrow_upward" />
        </Button>
      )}
    </div>
  )
}
