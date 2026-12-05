import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { Beside } from '@/components/Beside'
import { SessionPanel } from '@/components/SessionPanel'
import { EMPTY } from '@/lib/transcript'

afterEach(cleanup)

test('the browser and the terminal take turns beside the chat', async () => {
  const user = userEvent.setup()
  const on = { onShow: vi.fn(), onClose: vi.fn() }
  render(<Beside tabs={['browser', 'terminal']} shown="terminal" {...on} />)
  expect(screen.getByRole('tab', { name: 'Terminal' }).getAttribute('aria-selected')).toBe('true')
  await user.click(screen.getByRole('tab', { name: 'Browser' }))
  expect(on.onShow).toHaveBeenCalledWith('browser')
  await user.click(screen.getByLabelText('Close what is beside the chat'))
  expect(on.onClose).toHaveBeenCalled()
})

test('the panel opens the terminal only of a session that has one', async () => {
  const user = userEvent.setup()
  const onTerminal = vi.fn()
  const { rerender } = render(<SessionPanel session="s1" transcript={EMPTY} web={false} onOpen={vi.fn()} onClose={vi.fn()} />)
  expect(screen.queryByRole('button', { name: 'Open the terminal' })).toBeNull()
  rerender(<SessionPanel session="s1" transcript={EMPTY} web={false} onOpen={vi.fn()} onClose={vi.fn()} onTerminal={onTerminal} />)
  await user.click(screen.getByRole('button', { name: 'Open the terminal' }))
  expect(onTerminal).toHaveBeenCalled()
})
