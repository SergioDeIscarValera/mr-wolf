import type { SessionInfo } from '@/contracts.gen'
import { t } from '@/lib/i18n'

/** Where a session works, as a person reads it. */
export const placeOf = ({ project }: SessionInfo) => project ?? t('temporary.title')
