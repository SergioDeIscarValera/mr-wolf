import { useCallback, useEffect, useRef, useState } from 'react'
import type { Job, Options, Project, SessionInfo, UsageStatus } from '@/contracts.gen'
import { api } from '@/lib/api'

const REFRESH_MS = 30_000

/** The value already held when the new one says the same: nothing is drawn again for it. */
const unchanged =
  <T,>(next: T) =>
  (held: T) =>
    JSON.stringify(held) === JSON.stringify(next) ? held : next

/** The projects, the sessions, the jobs and the usage, refreshed on a timer and on demand; the options, until read. */
export function useWorkspace() {
  const [projects, setProjects] = useState<Project[]>([])
  const [sessions, setSessions] = useState<SessionInfo[]>([])
  const [jobs, setJobs] = useState<Job[]>([])
  const [usage, setUsage] = useState<UsageStatus>()
  const [options, setOptions] = useState<Options>()
  const [error, setError] = useState<string>()
  const optioned = useRef(false)

  const refresh = useCallback(async () => {
    try {
      const [nextProjects, nextSessions, nextJobs] = await Promise.all([
        api.projects(),
        api.sessions(),
        api.jobs(),
      ])
      setProjects(unchanged(nextProjects))
      setSessions(unchanged(nextSessions))
      setJobs(unchanged(nextJobs))
      setUsage(unchanged<UsageStatus | undefined>(await api.usage()))
      // The models of a login do not change while the page is open.
      if (!optioned.current) {
        setOptions(await api.options())
        optioned.current = true
      }
      setError(undefined)
    } catch (thrown) {
      setError((thrown as Error).message)
    }
  }, [])

  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- it sets state after the fetch, not in the effect
    void refresh()
    const timer = setInterval(() => void refresh(), REFRESH_MS)
    return () => clearInterval(timer)
  }, [refresh])

  return { projects, sessions, jobs, usage, options, error, refresh }
}
