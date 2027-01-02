import { t } from '@/lib/i18n'

/** Whether whoever needs the person comes up by itself: named and lit as the autopilot of a cockpit. */
export function Auto({ on, onToggle }: { on: boolean; onToggle: () => void }) {
  return (
    <button
      role="switch"
      aria-checked={on}
      aria-label={t('control.follow')}
      title={t('control.follow.about')}
      className="grid h-7 place-items-center rounded-md border px-2 text-[0.65rem] leading-none font-semibold tracking-wider text-muted-foreground uppercase outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring aria-checked:border-primary aria-checked:text-primary pointer-coarse:h-9"
      onClick={onToggle}
    >
      {t('control.auto')}
    </button>
  )
}
