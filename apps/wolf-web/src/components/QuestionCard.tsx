import { useState } from 'react'
import { Icon } from '@/components/Icon'
import { Button } from '@/components/ui/button'
import type { Item } from '@/lib/transcript'
import { cn } from '@/lib/utils'

interface Props {
  item: Extract<Item, { kind: 'question' }>
  onReply: (requestId: string, answers: Record<string, string>) => void
}

/** What the agent asks before going on: choices to take, or the person's own words. */
export function QuestionCard({ item, onReply }: Props) {
  const { questions, request_id } = item.request
  const [picked, setPicked] = useState<Record<string, string[]>>({})
  const [written, setWritten] = useState<Record<string, string>>({})
  const [sent, setSent] = useState(false)

  if (item.answers || !item.open || sent) {
    return (
      <div className="space-y-1.5 rounded-lg border bg-card p-3">
        {questions.map(({ question }) => (
          <p key={question} className="flex items-start gap-2">
            <Icon name="help" className="mt-0.5 text-[1.125rem]! text-muted-foreground" />
            <span>
              <span className="text-muted-foreground">{question}</span>{' '}
              <span className="font-medium">
                {item.answers?.[question] ?? (sent ? 'Sent.' : 'Not answered.')}
              </span>
            </span>
          </p>
        ))}
      </div>
    )
  }

  const answer = (question: string) =>
    written[question]?.trim() || (picked[question] ?? []).join(', ')
  const pick = (question: string, label: string, multiple: boolean) => {
    setWritten((held) => ({ ...held, [question]: '' }))
    setPicked((held) => {
      const taken = held[question] ?? []
      const next = taken.includes(label) ? taken.filter((one) => one !== label) : [...taken, label]
      return { ...held, [question]: multiple ? next : [label] }
    })
  }
  const submit = () => {
    setSent(true)
    onReply(request_id, Object.fromEntries(questions.map(({ question }) => [question, answer(question)])))
  }

  return (
    <div className="space-y-4 rounded-lg border border-primary/40 bg-primary/5 p-3">
      {questions.map(({ question, header, options = [], multiple = false }) => (
        <fieldset key={question} className="space-y-2">
          <legend className="flex items-start gap-2">
            <Icon name="help" className="mt-0.5 text-[1.125rem]! text-primary" />
            <span>
              {header && <span className="mr-2 text-xs text-muted-foreground">{header}</span>}
              <span className="font-medium">{question}</span>
            </span>
          </legend>
          <div className="flex flex-wrap gap-2">
            {options.map(({ label, description }) => {
              const taken = !written[question] && (picked[question] ?? []).includes(label)
              return (
                <button
                  key={label}
                  type="button"
                  aria-pressed={taken}
                  title={description || undefined}
                  className={cn(
                    'rounded-lg border px-3 py-1.5 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring',
                    taken ? 'border-primary bg-primary/15' : 'bg-card hover:bg-accent',
                  )}
                  onClick={() => pick(question, label, multiple)}
                >
                  <span className="block font-medium">{label}</span>
                  {description && (
                    <span className="block text-xs text-muted-foreground">{description}</span>
                  )}
                </button>
              )
            })}
          </div>
          <input
            aria-label={`Your own answer to: ${question}`}
            placeholder={multiple ? 'Pick any, or answer in your own words' : 'Or answer in your own words'}
            className="h-8 w-full rounded-lg border border-input bg-card px-3 text-sm outline-none placeholder:text-muted-foreground focus:border-ring/60"
            value={written[question] ?? ''}
            onChange={(event) => setWritten((held) => ({ ...held, [question]: event.target.value }))}
          />
        </fieldset>
      ))}
      <Button size="sm" disabled={!questions.every(({ question }) => answer(question))} onClick={submit}>
        Answer
      </Button>
    </div>
  )
}
