import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { t } from '@/lib/i18n'

export interface Asking {
  title: string
  body: string
  /** What the button that goes through with it says. */
  action: string
  onConfirm: () => void
}

/** A window that asks once more before something is lost. Escape, or the other button, keeps it. */
export function Confirm({ asking, onDone }: { asking?: Asking; onDone: () => void }) {
  return (
    <AlertDialog open={asking !== undefined} onOpenChange={(open) => !open && onDone()}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{asking?.title}</AlertDialogTitle>
          <AlertDialogDescription>{asking?.body}</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>{t('confirm.keep')}</AlertDialogCancel>
          <AlertDialogAction variant="destructive" onClick={asking?.onConfirm}>
            {asking?.action}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
