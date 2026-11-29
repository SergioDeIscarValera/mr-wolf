import { Icon } from '@/components/Icon'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import type { Options } from '@/contracts.gen'
import { t } from '@/lib/i18n'

interface Props {
  options?: Options
  /** The browser the session holds, by name. Empty: none. */
  browser: string
  /** A turn is running: what it drives cannot change under it. */
  disabled: boolean
  onChange: (browser: string) => void
}

// A select has no empty value: this stands for no browser.
const NONE = ' '

/** Which browser the session may drive from its next turn: one of the deployment's, or none. */
export function BrowserPick({ options, browser, disabled, onChange }: Props) {
  const browsers = options?.browsers ?? []
  if (browsers.length === 0) return null
  return (
    <Select
      value={browser || NONE}
      disabled={disabled}
      onValueChange={(name) => onChange(name === NONE ? '' : name)}
    >
      <SelectTrigger
        aria-label={t('browser.label')}
        title={disabled ? t('thinking.later') : t('browser.label')}
        className="h-7! min-w-0 gap-1 border-transparent bg-transparent! px-2 text-xs hover:bg-accent!"
      >
        <Icon name="language" className="text-[1rem]! text-muted-foreground" />
        <SelectValue />
      </SelectTrigger>
      <SelectContent position="popper" align="start" side="top">
        {browsers.map((name) => (
          <SelectItem key={name} value={name}>
            {name}
          </SelectItem>
        ))}
        <SelectItem value={NONE}>{t('browser.none')}</SelectItem>
      </SelectContent>
    </Select>
  )
}
