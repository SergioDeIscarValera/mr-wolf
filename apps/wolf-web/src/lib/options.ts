import type { Effort, Options } from '@/contracts.gen'
import { t } from '@/lib/i18n'

/** An effort level as a reader names it. */
export const effortName = (effort: Effort) => t(`effort.${effort}`)

const EFFORTS: Effort[] = ['low', 'medium', 'high', 'xhigh', 'max']

/** The most effort a model takes that is not above the one wanted, or its least; the wanted one where it says none. */
export const nearest = (efforts: Effort[], wanted: Effort) =>
  efforts.findLast((effort) => EFFORTS.indexOf(effort) <= EFFORTS.indexOf(wanted)) ?? efforts[0] ?? wanted

/** A model as the CLI names it, read as a person would: claude-haiku-4-5-20251001 is Haiku 4.5. */
export function modelLabel(id: string): string {
  const named = /^claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?:-\d{8})?$/.exec(id)
  if (!named) return id
  const [, family, major, minor] = named
  return `${family[0].toUpperCase()}${family.slice(1)} ${major}${minor ? `.${minor}` : ''}`
}

/** The name of a model, or its id when the engine does not list it. */
export const modelName = (options?: Options, id?: string | null) =>
  options?.models.find((model) => model.id === id)?.name ?? id ?? undefined
