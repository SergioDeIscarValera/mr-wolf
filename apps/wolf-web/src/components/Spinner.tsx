import { cn } from '@/lib/utils'
import { t } from '@/lib/i18n'

/** Work in progress. Drawn, not typeset, so it turns on its own centre. */
export function Spinner({ className }: { className?: string }) {
  return (
    <svg
      role="status"
      aria-label={t('chat.working')}
      viewBox="0 0 16 16"
      className={cn('size-4 shrink-0 animate-spin text-primary', className)}
    >
      <circle cx="8" cy="8" r="6.25" fill="none" stroke="currentColor" strokeWidth="1.5" opacity="0.25" />
      <path d="M8 1.75a6.25 6.25 0 0 1 6.25 6.25" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}
