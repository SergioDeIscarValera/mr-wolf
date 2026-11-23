import { useCallback, useEffect, useState } from 'react'
import type { Options, Project, SessionInfo, UsageStatus } from '@/contracts.gen'
import { api } from '@/lib/api'

const REFRESH_MS = 30_000

/** The projects, the sessions, the usage and the options, refreshed on a timer and on demand. */
export function useWorkspace() {
  const [projects, setProjects] = useState<Project[]>([])
  const [sessions, setSessions] = useState<SessionInfo[]>([])
  const [usage, setUsage] = useState<UsageStatus>()
  const [options, setOptions] = useState<Options>()
  const [error, setError] = useState<string>()

  const refresh = useCallback(async () => {
    try {
      const [nextProjects, nextSessions] = await Promise.all([api.projects(), api.sessions()])
      setProjects(nextProjects)
      setSessions(nextSessions)
      setUsage(await api.usage())
      setError(undefined)
    } catch (thrown) {
      setError((thrown as Error).message)
    }
  }, [])

  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- it sets state after the fetch, not in the effect
    void refresh()
    // The models of a login do not change while the page is open.
    api.options().then(setOptions, () => undefined)
    const timer = setInterval(() => void refresh(), REFRESH_MS)
    return () => clearInterval(timer)
  }, [refresh])

  return { projects, sessions, usage, options, error, refresh }
}
