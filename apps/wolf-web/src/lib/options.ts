import type { Effort, Options } from '@/contracts.gen'

/** An effort level as a reader names it. */
export const effortName = (effort: Effort) =>
  effort === 'xhigh' ? 'Extra high' : effort[0].toUpperCase() + effort.slice(1)

/** The name of a model, or its id when the engine does not list it. */
export const modelName = (options?: Options, id?: string | null) =>
  options?.models.find((model) => model.id === id)?.name ?? id ?? undefined
