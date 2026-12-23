import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger } from '@/components/ui/select'
import type { BrowserDialog, BrowserList } from '@/contracts.gen'
import { t } from '@/lib/i18n'

/** What the page of the browser asks, over its picture: it stands still until it is answered. */
export function PageDialog({ dialog, onAnswer }: { dialog: BrowserDialog; onAnswer: (accept: boolean, text: string) => void }) {
  const [text, setText] = useState(dialog.text ?? '')
  const leaves = dialog.kind === 'beforeunload'
  return (
    <div className="absolute inset-0 z-10 grid place-items-center overflow-y-auto bg-black/60 p-4">
      <form
        role="alertdialog"
        aria-labelledby="page-asks"
        aria-describedby="page-says"
        className="grid w-full max-w-sm gap-3 rounded-xl bg-popover p-4 text-sm text-popover-foreground ring-1 ring-foreground/10"
        onSubmit={(event) => {
          event.preventDefault()
          onAnswer(true, text)
        }}
        onKeyDown={(event) => event.key === 'Escape' && onAnswer(false, '')}
      >
        <h2 id="page-asks" className="font-medium">
          {t(leaves ? 'asks.leave' : 'asks.says')}
        </h2>
        <p id="page-says" className="max-h-60 overflow-y-auto break-words whitespace-pre-wrap text-muted-foreground">
          {leaves ? t('asks.unsaved') : dialog.message}
        </p>
        {dialog.kind === 'prompt' && (
          <input
            autoFocus
            aria-label={dialog.message || t('asks.says')}
            className="h-8 rounded-md border border-input bg-transparent px-2 text-base outline-none focus:border-ring/60 md:text-sm"
            value={text}
            onFocus={(event) => event.target.select()}
            onChange={(event) => setText(event.target.value)}
          />
        )}
        <div className="flex justify-end gap-2">
          {dialog.kind !== 'alert' && (
            <Button size="sm" variant="outline" type="button" onClick={() => onAnswer(false, '')}>
              {t(leaves ? 'asks.stay' : 'prompt.cancel')}
            </Button>
          )}
          <Button size="sm" type="submit" autoFocus={dialog.kind !== 'prompt'}>
            {t(leaves ? 'asks.go' : 'asks.accept')}
          </Button>
        </div>
      </form>
    </div>
  )
}

/**
 * The list pressed on the page, open where it is on its picture, which this fills. `onClosed`
 * comes once it is gone and the keys may be taken by something else.
 */
export function PageList({
  list,
  onPick,
  onClose,
  onClosed,
}: {
  list: BrowserList
  onPick: (option: number) => void
  onClose: () => void
  onClosed: () => void
}) {
  const groups: { name: string; options: { at: number; label: string; disabled?: boolean }[] }[] = []
  list.options.forEach(({ label, group = '', disabled }, at) => {
    if (groups.at(-1)?.name !== group) groups.push({ name: group, options: [] })
    groups.at(-1)!.options.push({ at, label, disabled })
  })
  const part = (of: number) => `${of * 100}%`
  return (
    <Select open value={String(list.chosen)} onValueChange={(at) => onPick(Number(at))} onOpenChange={(open) => !open && onClose()}>
      <SelectTrigger
        aria-label={t('asks.list')}
        className="absolute p-0 opacity-0"
        style={{ left: part(list.x), top: part(list.y), width: part(list.width), height: part(list.height) }}
      />
      <SelectContent
        position="popper"
        align="start"
        onCloseAutoFocus={(event) => {
          event.preventDefault()
          onClosed()
        }}
      >
        {groups.map(({ name, options }) => (
          <SelectGroup key={options[0].at}>
            {name && <SelectLabel>{name}</SelectLabel>}
            {options.map(({ at, label, disabled }) => (
              <SelectItem key={at} value={String(at)} disabled={disabled}>
                {label || '\u00a0'}
              </SelectItem>
            ))}
          </SelectGroup>
        ))}
      </SelectContent>
    </Select>
  )
}
