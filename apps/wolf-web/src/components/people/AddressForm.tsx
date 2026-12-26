import { type FormEvent, useId, useState } from 'react'
import { Failure } from '@/components/Failure'
import { Field } from '@/components/Field'
import { Spinner } from '@/components/Spinner'
import { Button } from '@/components/ui/button'
import type { Person } from '@/contracts.gen'
import { nameOf } from '@/hooks/usePeople'
import { useSending } from '@/hooks/useSending'

interface Props<T> {
  label: string
  action: string
  /** Offered as the address is typed. */
  known?: Person[]
  send: (email: string) => Promise<T>
  onDone: (answer: T) => void
}

/** Asks for the e-mail of somebody, and does with it what it is asked for. */
export function AddressForm<T>({ label, action, known = [], send: ask, onDone }: Props<T>) {
  const [email, setEmail] = useState('')
  const { sending, error, send } = useSending()
  const offered = useId()
  const submit = (event: FormEvent) => {
    event.preventDefault()
    void send(ask(email.trim()), (answer) => {
      setEmail('')
      onDone(answer)
    })
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-2">
      <div className="flex items-end gap-2">
        <Field
          className="flex-1"
          label={label}
          type="email"
          autoComplete="off"
          list={known.length > 0 ? offered : undefined}
          aria-invalid={error !== undefined}
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />
        <Button type="submit" size="lg" disabled={!email.trim() || sending}>
          {sending ? <Spinner className="size-4" /> : action}
        </Button>
      </div>
      <datalist id={offered}>
        {known.map((person) => (
          <option key={person.id} value={person.email}>
            {nameOf(person)}
          </option>
        ))}
      </datalist>
      <Failure>{error?.message}</Failure>
    </form>
  )
}
