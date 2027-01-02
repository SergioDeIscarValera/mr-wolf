import { type ClipboardEvent, type DragEvent, type KeyboardEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import { Icon } from '@/components/Icon'
import { Spinner } from '@/components/Spinner'
import { Button } from '@/components/ui/button'
import { VoiceBar } from '@/components/VoiceBar'
import type { Media } from '@/contracts.gen'
import { useDictation } from '@/hooks/useDictation'
import { useDraft, useKeepDraft, withSaid } from '@/hooks/useDraft'
import { t } from '@/lib/i18n'
import { hasMicrophone } from '@/lib/voice/microphone'

// Under a finger the keyboard has no Shift to hold for a new line: there Enter is one, and the
// button sends. Nor is the field focused unasked: a phone raises its keyboard for a field that
// holds the focus whenever the page wakes it, as a film leaving the whole screen does.
const TOUCH = '(pointer: coarse)'
const touching = () => window.matchMedia(TOUCH).matches

interface Props {
  /** The session what is written is kept for until it is sent. Left out, it goes with the page. */
  session?: string
  busy: boolean
  /** What was said is still arriving: the message is written, and sent once it is here. */
  loading?: boolean
  /** Whether the server writes down what the person says. */
  voice?: boolean
  /** Text put in the message from elsewhere, such as the terminal; `n` changes with each. */
  draft?: { text: string; n: number }
  /** What sits beside the send button: the settings of the session. */
  controls?: ReactNode
  /** Hands a file over and answers with what the session now calls it. */
  onAttach: (file: File) => Promise<Media>
  onPrompt: (text: string, media: Media[]) => void
  onStop: () => void
  /** Nobody came here to write to this one: it does not take the focus. */
  unasked?: boolean
  /** The person writes: what the message goes to may get ready for it. */
  onWrite?: () => void
}

/** A file on its way to the session: waiting for its id, holding it, or refused. */
interface Attached {
  key: number
  file: File
  /** Something to look at while it is only here: a picture is shown as itself. */
  preview?: string
  media?: Media
  failed?: string
}

export function Composer({ session, busy, loading, voice, draft, controls, onAttach, onPrompt, onStop, onWrite, unasked }: Props) {
  const [text, setText] = useDraft(session)
  const [attached, setAttached] = useState<Attached[]>([])
  const picker = useRef<HTMLInputElement>(null)
  const field = useRef<HTMLTextAreaElement>(null)
  const next = useRef(0)

  // Put after what is already written, never over it, and left to read before it is sent.
  const [drafted, setDrafted] = useState(draft?.n)
  if (draft && draft.n !== drafted) {
    setDrafted(draft.n)
    setText((written) => (written.trim() ? `${written.trimEnd()}\n\n${draft.text}` : draft.text))
  }
  useEffect(() => {
    if (draft) field.current?.focus()
  }, [draft])

  const attach = (files: Iterable<File>) => {
    for (const file of files) {
      const key = next.current++
      const preview = file.type.startsWith('image/') ? URL.createObjectURL(file) : undefined
      setAttached((held) => [...held, { key, file, preview }])
      const settle = (change: Partial<Attached>) =>
        setAttached((held) => held.map((one) => (one.key === key ? { ...one, ...change } : one)))
      onAttach(file).then(
        (media) => settle({ media }),
        (thrown: Error) => settle({ failed: thrown.message }),
      )
    }
  }
  const drop = (key: number) =>
    setAttached((held) =>
      held.filter((one) => {
        if (one.key === key && one.preview) URL.revokeObjectURL(one.preview)
        return one.key !== key
      }),
    )

  const ready = attached.filter((one) => !one.failed)
  const waiting = ready.some((one) => !one.media)
  const sendable = !loading && !waiting
  const empty = text.trim() === '' && ready.length === 0
  const submit = (message: string) => {
    onPrompt(message.trim(), ready.map((one) => one.media as Media))
    for (const { preview } of attached) if (preview) URL.revokeObjectURL(preview)
    setAttached([])
    setText('')
  }

  const dictation = useDictation((said, send) => {
    const whole = withSaid(text, said)
    if (send && sendable) submit(whole)
    else setText(whole)
  })
  const speaking = dictation.phase !== 'idle'
  const shown = withSaid(text, dictation.said)
  useKeepDraft(session, shown)
  // What is being said is followed to its last word.
  useEffect(() => {
    if (speaking && field.current) field.current.scrollTop = field.current.scrollHeight
  }, [speaking, shown])

  const onKeyDown = (event: KeyboardEvent) => {
    if (speaking) {
      if (event.key === 'Escape') dictation.cancel()
      if (event.key === 'Enter' && dictation.phase === 'listening') dictation.finish(true)
      return
    }
    const typed = event.shiftKey || event.nativeEvent.isComposing || touching()
    if (event.key === 'Enter' && !typed) {
      event.preventDefault()
      if (sendable && !empty) submit(text)
    }
  }
  const onPaste = (event: ClipboardEvent) => {
    // A screenshot is pasted as a file. Text pasted is left to the field.
    if (event.clipboardData.files.length === 0) return
    event.preventDefault()
    attach(event.clipboardData.files)
  }
  const onDrop = (event: DragEvent) => {
    event.preventDefault()
    attach(event.dataTransfer.files)
  }

  return (
    <div
      className="rounded-xl border border-input bg-card transition-colors focus-within:border-ring/60"
      onDragOver={(event) => event.preventDefault()}
      onDrop={onDrop}
    >
      {attached.length > 0 && (
        <ul className="flex flex-wrap gap-2 px-3 pt-3">
          {attached.map(({ key, file, preview, media, failed }) => (
            <li
              key={key}
              title={failed}
              className="relative flex h-14 max-w-48 items-center gap-2 overflow-hidden rounded-lg border bg-background pr-7 aria-invalid:border-destructive"
              aria-invalid={failed !== undefined}
            >
              {preview ? (
                <img src={preview} alt="" className="size-14 object-cover" />
              ) : (
                <Icon name="draft" className="ml-3 text-[1.25rem]! text-muted-foreground" />
              )}
              <span className={preview ? 'sr-only' : 'truncate text-xs'}>{file.name}</span>
              {!media && !failed && <Spinner className="absolute top-1 left-1 size-3.5 text-primary" />}
              <button
                type="button"
                aria-label={t('composer.remove', { name: file.name })}
                className="absolute top-0.5 right-0.5 grid size-6 place-items-center rounded-md bg-background/80 text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
                onClick={() => drop(key)}
              >
                <Icon name="close" className="text-[0.875rem]!" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <textarea
        ref={field}
        autoFocus={!unasked && !touching()}
        aria-label={t('composer.message')}
        placeholder={t(speaking ? 'voice.listening' : loading ? 'composer.loading' : busy ? 'composer.busy' : 'composer.idle')}
        rows={1}
        className="field-sizing-content block max-h-48 min-h-10 w-full resize-none bg-transparent px-3.5 pt-3 text-base leading-relaxed outline-none placeholder:text-muted-foreground md:text-sm"
        value={shown}
        readOnly={speaking}
        onChange={(event) => {
          setText(event.target.value)
          if (event.target.value.trim()) onWrite?.()
        }}
        onKeyDown={onKeyDown}
        onPaste={onPaste}
      />
      {dictation.failed && (
        <p role="alert" className="px-3.5 pt-1 text-xs text-destructive">
          {t(`voice.failed.${dictation.failed}`)}
        </p>
      )}
      {speaking ? (
        <VoiceBar
          phase={dictation.phase}
          levelRef={dictation.levelRef}
          onCancel={dictation.cancel}
          onFinish={dictation.finish}
        />
      ) : (
        <div className="flex items-center gap-1 p-2 pt-1">
          <input
            ref={picker}
            type="file"
            multiple
            hidden
            aria-label={t('composer.attach')}
            onChange={(event) => {
              attach(event.target.files ?? [])
              event.target.value = ''
            }}
          />
          <button
            type="button"
            title={t('composer.attach')}
            aria-label={t('composer.attach.pick')}
            className="grid size-8 shrink-0 place-items-center rounded-lg text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
            onClick={() => picker.current?.click()}
          >
            <Icon name="attach_file" className="text-[1.125rem]!" />
          </button>
          <div className="flex min-w-0 flex-1 items-center gap-1">{controls}</div>
          {busy && (
            <Button size="icon" variant="destructive" aria-label={t('composer.stop')} onClick={onStop}>
              <Icon name="stop" className="text-[1.125rem]!" />
            </Button>
          )}
          {empty && voice && hasMicrophone() ? (
            <Button
              size="icon"
              title={t('voice.start')}
              aria-label={t('voice.start')}
              onClick={(event) => {
                // The second press of whoever sends a message with two is not for the microphone.
                if (event.detail > 1) return
                dictation.start()
                onWrite?.()
                if (!touching()) field.current?.focus()
              }}
            >
              <Icon name="mic" className="text-[1.125rem]!" />
            </Button>
          ) : (
            <Button
              size="icon"
              aria-label={t('composer.send')}
              disabled={!sendable || empty}
              onClick={() => submit(text)}
            >
              <Icon name="arrow_upward" className="text-[1.125rem]!" />
            </Button>
          )}
        </div>
      )}
    </div>
  )
}
