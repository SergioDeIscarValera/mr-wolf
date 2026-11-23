import { useState } from 'react'
import type { Effort, Options } from '@/contracts.gen'

const KEY = 'wolf.choice'

interface Stored {
  model?: string
  effort?: Effort
}

function read(): Stored {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? '{}') as Stored
  } catch {
    return {}
  }
}

/** The model and effort the next session opens with: the last ones picked, else the defaults. */
export function useChoice(options?: Options) {
  const [stored, setStored] = useState(read)
  const models = options?.models ?? []
  const offered = (id?: string | null) => models.find((one) => one.id === id)
  const model = offered(stored.model) ?? offered(options?.model) ?? models[0]
  const efforts = model?.efforts ?? []
  const has = (level?: Effort | null) => efforts.find((one) => one === level)
  const effort = has(stored.effort) ?? has(options?.effort) ?? efforts[0]

  const choose = (next: Stored) => {
    const merged = { ...stored, ...next }
    setStored(merged)
    localStorage.setItem(KEY, JSON.stringify(merged))
  }
  return { models, model, efforts, effort, choose }
}
