import type { Notice } from '@/contracts.gen'
import { addressOf } from '@/lib/address'
import { language, t } from '@/lib/i18n'

/** A notice as the device puts it on its screen. `data` is the address it opens. */
export function shown({ kind, text = '', session, project, title }: Notice) {
  const body =
    kind === 'hello' ? t('notice.hello.body') : kind === 'disk' ? t('notice.disk.body', { used: text }) : text || (title ?? '')
  return {
    title: [project, t(`notice.${kind}`)].filter(Boolean).join(' · '),
    body,
    lang: language(),
    icon: '/icon-192.png',
    badge: '/badge.png',
    // One for each session, the last: a new one takes its place, and sounds again.
    tag: session ?? kind,
    renotify: true,
    requireInteraction: kind === 'question' || kind === 'permission',
    // A temporary chat has no address: its page, still open, is all there is of it.
    data: session && project ? addressOf({ project, session }) : undefined,
  }
}
