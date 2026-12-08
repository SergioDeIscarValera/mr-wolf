import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { OwnPrompt } from '@/components/OwnPrompt'
import type { Said } from '@/lib/transcript'

afterEach(cleanup)

const said: Said = {
  kind: 'prompt',
  seq: 4,
  text: 'Wax it.',
  media: [{ mime: 'image/png', id: 'm1' }],
  sender: '',
  id: 'p2',
}

test('a prompt edited is said again from where it was, with its files and the files put back if asked', async () => {
  const user = userEvent.setup()
  const onRewind = vi.fn()
  render(<OwnPrompt session="s1" item={said} onRewind={onRewind} onVersion={vi.fn()} />)
  await user.click(screen.getByRole('button', { name: 'Edit' }))
  const field = screen.getByRole('textbox', { name: 'Edit' })
  await user.clear(field)
  await user.type(field, 'Polish it.')
  await user.click(screen.getByRole('checkbox'))
  await user.click(screen.getByRole('button', { name: 'Send' }))
  expect(onRewind).toHaveBeenCalledWith({ prompt_id: 'p2', text: 'Polish it.', media: said.media, files: true })
  expect(screen.queryByRole('textbox')).toBeNull()
})

test('a prompt retried is said as it was, and the person picks whether the files go back', async () => {
  const user = userEvent.setup()
  const onRewind = vi.fn()
  render(<OwnPrompt session="s1" item={said} onRewind={onRewind} />)
  await user.click(screen.getByRole('button', { name: 'Retry' }))
  await user.click(screen.getByRole('button', { name: 'Conversation only' }))
  expect(onRewind).toHaveBeenCalledWith({ prompt_id: 'p2', text: 'Wax it.', media: said.media, files: false })
})

test('the versions of a point are gone through one by one, and only while nothing runs', async () => {
  const user = userEvent.setup()
  const onVersion = vi.fn()
  const { rerender } = render(
    <OwnPrompt session="s1" item={said} versions={['p1', 'p2']} onRewind={vi.fn()} onVersion={onVersion} />,
  )
  expect(screen.getByLabelText('Version 2 of 2').textContent).toBe('2/2')
  expect((screen.getByRole('button', { name: 'Later version' }) as HTMLButtonElement).disabled).toBe(true)
  await user.click(screen.getByRole('button', { name: 'Earlier version' }))
  expect(onVersion).toHaveBeenCalledWith({ prompt_id: 'p1', instead: 'p2' })
  // While the agent works the conversation stays as it is.
  rerender(<OwnPrompt session="s1" item={said} versions={['p1', 'p2']} />)
  expect(screen.queryByRole('button', { name: 'Edit' })).toBeNull()
  expect((screen.getByRole('button', { name: 'Earlier version' }) as HTMLButtonElement).disabled).toBe(true)
})
