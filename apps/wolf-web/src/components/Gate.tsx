import { type ReactNode, useCallback, useEffect, useState } from 'react'
import { Login } from '@/components/Login'
import { Spinner } from '@/components/Spinner'
import type { Access, Person } from '@/contracts.gen'
import { UNAUTHENTICATED, api } from '@/lib/api'

interface Props {
  /** The app, handed the way out and who came in when this deployment has a login. */
  children: (logout?: () => void, person?: Person) => ReactNode
}

/** Stands in front of the app until the API says who is asking may come in. */
export function Gate({ children }: Props) {
  const [access, setAccess] = useState<Access>()
  const [error, setError] = useState<string>()

  // Asked again each time: whether more than one person comes in may have changed since.
  const ask = useCallback(() => void api.access().then(setAccess, (thrown: Error) => setError(thrown.message)), [])

  useEffect(() => {
    ask()
    // Any call may find the session gone: back to the door.
    window.addEventListener(UNAUTHENTICATED, ask)
    return () => window.removeEventListener(UNAUTHENTICATED, ask)
  }, [ask])

  if (!access) {
    return (
      <main className="grid h-(--screen) place-items-center text-muted-foreground">
        {error ? <p role="alert">{error}</p> : <Spinner className="size-5" />}
      </main>
    )
  }
  if (!access.authenticated) return <Login shared={access.shared} onDone={setAccess} />
  const logout = () => void api.logout().then(ask)
  return children(access.login ? logout : undefined, access.person ?? undefined)
}
