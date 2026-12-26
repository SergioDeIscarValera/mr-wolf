import { Icon } from '@/components/Icon'

/** What kept something from being done, beside where it was asked for. */
export function Failure({ children }: { children?: string }) {
  if (!children) return null
  return (
    <p role="alert" className="flex items-start gap-1.5 text-xs text-destructive">
      <Icon name="error" className="text-[1rem]!" />
      {children}
    </p>
  )
}
