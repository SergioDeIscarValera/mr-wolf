import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'

interface Props<T extends string | number> {
  label: string
  options: T[]
  chosen: T
  says: (option: T) => string
  onChoose: (option: T) => void
}

/** One of a few, in a list that opens. What is chosen is among them even when it is none of them. */
export function Pick<T extends string | number>({ label, options, chosen, says, onChoose }: Props<T>) {
  const all = options.includes(chosen) ? options : [chosen, ...options]
  return (
    <Select value={String(chosen)} onValueChange={(next) => onChoose(all.find((option) => String(option) === next) ?? chosen)}>
      <SelectTrigger aria-label={label}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent position="popper" align="end">
        {all.map((option) => (
          <SelectItem key={option} value={String(option)}>
            {says(option)}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}
