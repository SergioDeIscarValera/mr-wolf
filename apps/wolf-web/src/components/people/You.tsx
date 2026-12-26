import { type FormEvent, useState } from 'react'
import { Failure } from '@/components/Failure'
import { Field } from '@/components/Field'
import { Browsers } from '@/components/people/Browsers'
import { Button } from '@/components/ui/button'
import { usePeople } from '@/hooks/usePeople'
import { useSending } from '@/hooks/useSending'
import type { Person } from '@/contracts.gen'
import { api } from '@/lib/api'
import { t } from '@/lib/i18n'
import { PASSWORD_LENGTH } from '@/lib/password'

/** What a person says of themselves, and the browsers they are logged in on. */
export function You({ me }: { me: Person }) {
  const { admin } = usePeople()
  return (
    <>
      <Identity me={me} />
      {admin ? (
        <p className="border-t pt-3 text-xs text-muted-foreground">{t('people.password.admin')}</p>
      ) : (
        <Password />
      )}
      <Browsers />
    </>
  )
}

function Identity({ me }: { me: Person }) {
  const [name, setName] = useState(me.name ?? '')
  const [email, setEmail] = useState(me.email ?? '')
  const { sending, error, send } = useSending()
  const [saved, setSaved] = useState(false)
  const wanted = { name: name.trim(), email: email.trim() }
  const changed = wanted.name !== me.name || wanted.email !== me.email
  const submit = (event: FormEvent) => {
    event.preventDefault()
    void send(api.changeMe(wanted), () => setSaved(true))
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-3">
      <Field label={t('people.name')} autoComplete="name" maxLength={60} value={name} onChange={(event) => setName(event.target.value)} />
      <Field label={t('people.email')} type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} />
      <Failure>{error?.message}</Failure>
      <Sent action={t('people.save')} ready={changed && Boolean(wanted.name && wanted.email)} sending={sending} done={saved && !changed ? t('people.saved') : ''} />
    </form>
  )
}

function Password() {
  const [current, setCurrent] = useState('')
  const [password, setPassword] = useState('')
  const { sending, error, send } = useSending()
  const [done, setDone] = useState(false)
  const submit = (event: FormEvent) => {
    event.preventDefault()
    void send(api.changeMe({ current, password }), () => {
      setCurrent('')
      setPassword('')
      setDone(true)
    })
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-3 border-t pt-3">
      <h3 className="font-medium">{t('people.password')}</h3>
      <Field
        label={t('people.password.current')}
        type="password"
        autoComplete="current-password"
        value={current}
        onChange={(event) => setCurrent(event.target.value)}
      />
      <Field
        label={t('people.password.new')}
        hint={t('join.password.hint')}
        type="password"
        autoComplete="new-password"
        value={password}
        onChange={(event) => setPassword(event.target.value)}
      />
      <Failure>{error?.message}</Failure>
      <Sent
        action={t('people.password.change')}
        ready={Boolean(current) && password.length >= PASSWORD_LENGTH}
        sending={sending}
        done={done && !password ? t('people.password.changed') : ''}
      />
    </form>
  )
}

/** The button that sends a form, and the word that it was taken. */
function Sent({ action, ready, sending, done }: { action: string; ready: boolean; sending: boolean; done: string }) {
  return (
    <div className="flex items-center gap-3">
      <Button type="submit" variant="outline" disabled={!ready || sending}>
        {action}
      </Button>
      <p role="status" className="text-xs text-muted-foreground">
        {done}
      </p>
    </div>
  )
}
