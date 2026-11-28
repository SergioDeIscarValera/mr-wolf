import { type FormEvent, type ReactNode, useEffect, useState } from 'react'
import { Icon } from '@/components/Icon'
import { Logo, Wordmark } from '@/components/Logo'
import { Spinner } from '@/components/Spinner'
import { Button } from '@/components/ui/button'
import type { Access } from '@/contracts.gen'
import { UNAUTHENTICATED, api } from '@/lib/api'
import { t } from '@/lib/i18n'

interface Props {
  /** The app, handed the way out when this deployment has a login. */
  children: (logout?: () => void) => ReactNode
}

/** Stands in front of the app until the API says who is asking may come in. */
export function Gate({ children }: Props) {
  const [access, setAccess] = useState<Access>()
  const [error, setError] = useState<string>()

  useEffect(() => {
    api.access().then(setAccess, (thrown: Error) => setError(thrown.message))
    // Any call may find the session gone: back to the door.
    const closed = () => setAccess({ login: true, authenticated: false })
    window.addEventListener(UNAUTHENTICATED, closed)
    return () => window.removeEventListener(UNAUTHENTICATED, closed)
  }, [])

  if (!access) {
    return (
      <main className="grid h-(--screen) place-items-center text-muted-foreground">
        {error ? <p role="alert">{error}</p> : <Spinner className="size-5" />}
      </main>
    )
  }
  if (!access.authenticated) return <Login onDone={setAccess} />
  const logout = () => void api.logout().then(() => setAccess({ login: true, authenticated: false }))
  return children(access.login ? logout : undefined)
}

function Login({ onDone }: { onDone: (access: Access) => void }) {
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string>()
  const [sending, setSending] = useState(false)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setSending(true)
    api
      .login(password)
      .then(onDone, (thrown: Error) => setError(thrown.message))
      .finally(() => setSending(false))
  }

  return (
    <main className="grid h-(--screen) place-items-center p-6">
      <form onSubmit={submit} className="flex w-full max-w-xs flex-col gap-3">
        <h1 className="mb-4 flex flex-col items-center gap-4 text-4xl">
          <Logo tie className="size-20" />
          <Wordmark />
        </h1>
        <label className="flex flex-col gap-1.5 text-xs text-muted-foreground">
          {t('login.password')}
          <input
            autoFocus
            type="password"
            autoComplete="current-password"
            aria-invalid={error !== undefined}
            className="h-9 rounded-lg border border-input bg-card px-3 text-sm text-foreground outline-none focus:border-ring/60 aria-invalid:border-destructive"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        {error && (
          <p role="alert" className="flex items-center gap-1.5 text-xs text-destructive">
            <Icon name="error" className="text-[1rem]!" />
            {error}
          </p>
        )}
        <Button type="submit" disabled={!password || sending}>
          {sending ? <Spinner className="size-4" /> : t('login.submit')}
        </Button>
      </form>
    </main>
  )
}
