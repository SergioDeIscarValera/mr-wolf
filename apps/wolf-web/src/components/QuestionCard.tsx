import { useState } from 'react'
import { Icon } from '@/components/Icon'
import { Button } from '@/components/ui/button'
import type { Item } from '@/lib/transcript'
import { cn } from '@/lib/utils'
import { t } from '@/lib/i18n'

interface Props {
  item: Extract<Item, { kind: 'question' }>
  onReply: (requestId: string, answers: Record<string, string>) => void
}

/** What the agent asks before going on: choices to take, or the person's own words. */
export function QuestionCard({ item, onReply }: Props) {
  const { questions, request_id } = item.request
  const [picked, setPicked] = useState<Record<string, string[]>>({})
  const [written, setWritten] = useState<Record<string, string | undefined>>({})
  const [sent, setSent] = useState(false)

  if (item.answers || !item.open || sent) {
    return (
      <dl className="divide-y rounded-lg border bg-card">
        {questions.map(({ question }) => {
          const answer = item.answers?.[question]
          return (
            <div key={question} className="flex items-start gap-2.5 px-3 py-2.5">
              <Icon
                name={answer ? 'check' : 'help'}
                className="mt-px text-[1.125rem]! text-muted-foreground"
              />
              <div className="min-w-0">
                <dt className="text-xs text-muted-foreground">{question}</dt>
                <dd className={cn('font-medium', !answer && 'font-normal text-muted-foreground')}>
                  {answer ?? t(sent ? 'question.sent' : 'question.unanswered')}
                </dd>
              </div>
            </div>
          )
        })}
      </dl>
    )
  }

  const answer = (question: string) =>
    written[question] === undefined ? (picked[question] ?? []).join(', ') : written[question].trim()
  const pick = (question: string, label: string, multiple: boolean) => {
    setWritten((held) => ({ ...held, [question]: undefined }))
    setPicked((held) => {
      const taken = held[question] ?? []
      const next = taken.includes(label) ? taken.filter((one) => one !== label) : [...taken, label]
      return { ...held, [question]: multiple ? next : [label] }
    })
  }
  const answered = questions.filter(({ question }) => answer(question)).length
  const submit = () => {
    setSent(true)
    onReply(request_id, Object.fromEntries(questions.map(({ question }) => [question, answer(question)])))
  }

  return (
    <section aria-label={t('question.title')} className="rounded-lg border border-primary/40 bg-card">
      <div className="divide-y">
        {questions.map(({ question, header, options = [], multiple = false }) => {
          const own = written[question] !== undefined
          return (
            <div
              key={question}
              role={multiple ? 'group' : 'radiogroup'}
              aria-label={question}
              className="space-y-2 p-3"
            >
              <div>
                <p className="text-xs text-muted-foreground">
                  {header ? `${header}. ` : ''}
                  {t(multiple ? 'question.any' : 'question.one')}
                </p>
                <p className="text-sm font-medium">{question}</p>
              </div>
              <div className="space-y-1">
                {options.map(({ label, description }) => (
                  <Option
                    key={label}
                    label={label}
                    description={description}
                    multiple={multiple}
                    taken={!own && (picked[question] ?? []).includes(label)}
                    onPick={() => pick(question, label, multiple)}
                  />
                ))}
                <Option
                  label={t('question.other')}
                  multiple={multiple}
                  taken={own}
                  onPick={() => setWritten((held) => ({ ...held, [question]: own ? undefined : '' }))}
                />
                {own && (
                  <input
                    autoFocus
                    aria-label={t('question.own', { question })}
                    placeholder={t('question.words')}
                    className="ml-8 h-8 w-[calc(100%-2rem)] rounded-md border border-input bg-background px-2.5 text-sm outline-none placeholder:text-muted-foreground focus:border-ring/60"
                    value={written[question]}
                    onChange={(event) =>
                      setWritten((held) => ({ ...held, [question]: event.target.value }))
                    }
                  />
                )}
              </div>
            </div>
          )
        })}
      </div>
      <div className="flex items-center justify-between gap-3 border-t px-3 py-2">
        <span className="text-xs text-muted-foreground">
          {t('question.count', { answered, total: questions.length })}
        </span>
        <Button size="sm" disabled={answered < questions.length} onClick={submit}>
          {t('question.send')}
        </Button>
      </div>
    </section>
  )
}

interface OptionProps {
  label: string
  description?: string
  multiple: boolean
  taken: boolean
  onPick: () => void
}

/** One choice, as a row: a circle when only one may be taken, a square when several may. */
function Option({ label, description, multiple, taken, onPick }: OptionProps) {
  return (
    <button
      type="button"
      role={multiple ? 'checkbox' : 'radio'}
      aria-checked={taken}
      className={cn(
        'flex w-full items-center gap-3 rounded-md px-2 py-1.5 text-left outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring',
        taken && 'bg-primary/10 hover:bg-primary/15',
      )}
      onClick={onPick}
    >
      <span
        aria-hidden
        className={cn(
          'grid size-4 shrink-0 place-items-center border border-muted-foreground/60',
          multiple ? 'rounded-[4px]' : 'rounded-full',
          taken && 'border-primary bg-primary text-primary-foreground',
        )}
      >
        {taken && <Icon name="check" className="text-[0.75rem]!" />}
      </span>
      <span className="min-w-0">
        <span>{label}</span>
        {description && <span className="ml-2 text-xs text-muted-foreground">{description}</span>}
      </span>
    </button>
  )
}
