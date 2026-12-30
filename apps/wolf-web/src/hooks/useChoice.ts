import { useCallback, useState } from 'react'
import type { Effort, Options } from '@/contracts.gen'

const KEY = 'wolf.choice'

interface Stored {
  model?: string
  effort?: Effort
  /** The level that was picked, if one was: what it stands for may change after. */
  level?: string
  /** A browser by name, or empty for none. Unset: whatever the deployment gives. */
  browser?: string
}

function read(): Stored {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? '{}') as Stored
  } catch {
    return {}
  }
}

/** The model, effort and browser the next session opens with: the last ones picked, else the defaults. */
export function useChoice(options?: Options) {
  const [stored, setStored] = useState(read)
  const models = options?.models ?? []
  const offered = (id?: string | null) => models.find((one) => one.id === id)
  const levels = options?.levels
  const level = levels?.find(({ name }) => name === stored.level)
  const model = offered(level?.model) ?? offered(stored.model) ?? offered(options?.model) ?? models[0]
  const efforts = model?.efforts ?? []
  const has = (level?: Effort | null) => efforts.find((one) => one === level)
  const effort = has(level?.effort) ?? has(stored.effort) ?? has(options?.effort) ?? efforts[0]

  // The same function while the levels are. A field left out of `next` keeps what was stored.
  const choose = useCallback((next: Omit<Stored, 'level'>) => {
    setStored((held) => {
      const model = next.model ?? held.model
      const effort = next.effort ?? held.effort
      const thinks = next.model ?? next.effort
      const merged = {
        model,
        effort,
        level: thinks ? levels?.find((one) => one.model === model && one.effort === effort)?.name : held.level,
        browser: next.browser ?? held.browser,
      }
      localStorage.setItem(KEY, JSON.stringify(merged))
      return merged
    })
  }, [levels])
  // One this deployment no longer names is forgotten: the session then gets its default.
  const known = stored.browser === '' || (options?.browsers ?? []).includes(stored.browser ?? '')
  const browser = known ? stored.browser : undefined
  return { models, model, efforts, effort, browser, choose }
}
