import { useCallback, useEffect, useRef, useState } from 'react'
import type { BrowserStatus, Change, Job, Options, Person, Project, SessionInfo, UsageStatus } from '@/contracts.gen'
import { api } from '@/lib/api'

// Nothing waits on this timer but the usage: every list is read again when the API says it changed.
const REFRESH_MS = 30_000
const RETRY_MS = 1000

/** The value already held when the new one says the same: nothing is drawn again for it. */
const unchanged =
  <T,>(next: T) =>
  (held: T) =>
    JSON.stringify(held) === JSON.stringify(next) ? held : next

/**
 * The projects, the sessions, the jobs, the usage and whether the browser of the server is
 * signed in. Each list is read again the moment the API says it changed, and all of it on a
 * slow timer while the page is looked at, and on demand; the options, until read; the browser and
 * the people, once listening and then when told.
 */
export function useWorkspace() {
  const [projects, setProjects] = useState<Project[]>([])
  const [sessions, setSessions] = useState<SessionInfo[]>([])
  const [jobs, setJobs] = useState<Job[]>([])
  const [usage, setUsage] = useState<UsageStatus>()
  const [options, setOptions] = useState<Options>()
  const [browser, setBrowser] = useState<BrowserStatus>()
  const [people, setPeople] = useState<Person[]>([])
  const [error, setError] = useState<string>()
  // Whether the lists were read once: until then an empty list says nothing.
  const [loaded, setLoaded] = useState(false)
  const optioned = useRef(false)
  // The browser is read on every word of it: only the answer to the last read is kept.
  const asked = useRef(0)

  const read = useCallback(async (what: Change['changed']) => {
    if (what === 'projects') setProjects(unchanged(await api.projects()))
    if (what === 'sessions') setSessions(unchanged(await api.sessions()))
    if (what === 'jobs') setJobs(unchanged(await api.jobs()))
    if (what === 'people') setPeople(unchanged(await api.people()))
    if (what === 'settings') {
      setOptions(unchanged<Options | undefined>(await api.options()))
      setUsage(unchanged<UsageStatus | undefined>(await api.usage()))
    }
    if (what === 'browser') {
      const read = ++asked.current
      const status = await api.browserStatus()
      if (read === asked.current) setBrowser(unchanged<BrowserStatus | undefined>(status))
    }
  }, [])

  const refresh = useCallback(async () => {
    try {
      await Promise.all([read('projects'), read('sessions'), read('jobs')])
      setLoaded(true)
      setUsage(unchanged<UsageStatus | undefined>(await api.usage()))
      // They change only when the administrator says so, and then it is told.
      if (!optioned.current) {
        setOptions(await api.options())
        optioned.current = true
      }
      setError(undefined)
    } catch (thrown) {
      setError((thrown as Error).message)
    }
  }, [read])

  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- it sets state after the fetch, not in the effect
    void refresh()
    // A page nobody looks at asks for nothing: reading the usage starts a process on the server.
    const look = () => {
      if (!document.hidden) void refresh()
    }
    const timer = setInterval(look, REFRESH_MS)
    document.addEventListener('visibilitychange', look)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', look)
    }
  }, [refresh])

  useEffect(() => {
    let socket: WebSocket
    let retry: ReturnType<typeof setTimeout>
    let left = false
    let dropped = false
    const listen = () => {
      socket = api.changes()
      // What changed while nobody listened was never told: read it all once back.
      socket.onopen = () => {
        read('browser').catch(() => {})
        read('people').catch(() => {})
        if (dropped) void refresh()
      }
      socket.onmessage = (message) => {
        const { changed } = JSON.parse(message.data) as Change
        // A list that cannot be read now is read by the timer: the error shows then.
        read(changed).catch(() => {})
      }
      socket.onclose = () => {
        dropped = true
        if (!left) retry = setTimeout(listen, RETRY_MS)
      }
    }
    listen()
    return () => {
      left = true
      clearTimeout(retry)
      socket.close()
    }
  }, [read, refresh])

  return { projects, sessions, jobs, usage, options, browser, people, error, loaded, read, refresh }
}
