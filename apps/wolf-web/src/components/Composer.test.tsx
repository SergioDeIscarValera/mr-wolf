import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { Composer } from '@/components/Composer'
import type { Media } from '@/contracts.gen'

afterEach(cleanup)
beforeEach(() => {
  // jsdom draws nothing, so it has no address for a picture that is only in memory.
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => 'blob:shot', revokeObjectURL: vi.fn() }))
})

const kept = (file: File, id: string): Media => ({ mime: file.type, name: file.name, size: file.size, id })

function composer(onAttach = vi.fn(async (file: File) => kept(file, `m-${file.name}`))) {
  const on = { onAttach, onPrompt: vi.fn(), onStop: vi.fn() }
  render(<Composer busy={false} {...on} />)
  return on
}

test('files picked go with the prompt, each by the id the session gave it', async () => {
  const user = userEvent.setup()
  const { onAttach, onPrompt } = composer()
  const shot = new File(['x'], 'dent.png', { type: 'image/png' })
  const notes = new File(['y'], 'notes.pdf', { type: 'application/pdf' })
  await user.upload(screen.getByLabelText('Attach files'), [shot, notes])
  expect(onAttach).toHaveBeenCalledTimes(2)
  expect(await screen.findByText('notes.pdf')).toBeTruthy()

  await user.type(screen.getByLabelText('Message'), 'Can this be fixed?{Enter}')
  expect(onPrompt).toHaveBeenCalledWith('Can this be fixed?', [kept(shot, 'm-dent.png'), kept(notes, 'm-notes.pdf')])
  expect(screen.queryByText('notes.pdf')).toBeNull()
})

test('a file alone is a prompt, and one removed does not go', async () => {
  const user = userEvent.setup()
  const { onPrompt } = composer()
  const shot = new File(['x'], 'dent.png', { type: 'image/png' })
  const notes = new File(['y'], 'notes.pdf', { type: 'application/pdf' })
  await user.upload(screen.getByLabelText('Attach files'), [shot, notes])
  await user.click(await screen.findByRole('button', { name: 'Remove notes.pdf' }))
  await waitFor(() => expect((screen.getByRole('button', { name: 'Send' }) as HTMLButtonElement).disabled).toBe(false))
  await user.click(screen.getByRole('button', { name: 'Send' }))
  expect(onPrompt).toHaveBeenCalledWith('', [kept(shot, 'm-dent.png')])
})

test('nothing is sent while a file is still on its way, and a refused one stays behind', async () => {
  const user = userEvent.setup()
  let arrive: (media: Media) => void = () => undefined
  const onAttach = vi
    .fn<(file: File) => Promise<Media>>()
    .mockImplementationOnce(() => new Promise((resolve) => (arrive = resolve)))
    .mockRejectedValueOnce(new Error('A file is 26214400 bytes at most.'))
  const { onPrompt } = composer(onAttach)
  const film = new File(['x'], 'film.mp4', { type: 'video/mp4' })
  await user.upload(screen.getByLabelText('Attach files'), [film, new File(['y'], 'huge.zip')])
  await user.type(screen.getByLabelText('Message'), 'Watch this.{Enter}')
  expect(onPrompt).not.toHaveBeenCalled()

  arrive(kept(film, 'm1'))
  await waitFor(() => expect((screen.getByRole('button', { name: 'Send' }) as HTMLButtonElement).disabled).toBe(false))
  await user.click(screen.getByRole('button', { name: 'Send' }))
  expect(onPrompt).toHaveBeenCalledWith('Watch this.', [kept(film, 'm1')])
})

test('a screenshot pasted into the message is attached', async () => {
  const user = userEvent.setup()
  const { onAttach } = composer()
  await user.click(screen.getByLabelText('Message'))
  await user.paste({ files: [new File(['x'], 'image.png', { type: 'image/png' })] } as unknown as DataTransfer)
  expect(onAttach).toHaveBeenCalledTimes(1)
})

test('text from the terminal goes after what is written, and waits there to be sent', async () => {
  const user = userEvent.setup()
  const on = { onAttach: vi.fn(), onPrompt: vi.fn(), onStop: vi.fn() }
  const { rerender } = render(<Composer busy={false} {...on} />)
  await user.type(screen.getByLabelText('Message'), 'It says this:')
  rerender(<Composer busy={false} draft={{ text: '```\nE: Permission denied\n```', n: 1 }} {...on} />)
  const field = screen.getByLabelText<HTMLTextAreaElement>('Message')
  expect(field.value).toBe('It says this:\n\n```\nE: Permission denied\n```')
  expect(document.activeElement).toBe(field)
  expect(on.onPrompt).not.toHaveBeenCalled()
  // The same text handed over again is put again: each hand-over is its own.
  rerender(<Composer busy={false} draft={{ text: 'again', n: 2 }} {...on} />)
  expect(field.value.endsWith('\n\nagain')).toBe(true)
})

test('under a finger Enter starts a new line, and the button sends', async () => {
  const user = userEvent.setup()
  vi.spyOn(window, 'matchMedia').mockImplementation(
    (query) => ({ matches: query === '(pointer: coarse)', media: query }) as MediaQueryList,
  )
  const { onPrompt } = composer()
  await user.type(screen.getByLabelText('Message'), 'Clean the car.{Enter}Then the house.')
  expect(onPrompt).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: 'Send' }))
  expect(onPrompt).toHaveBeenCalledWith('Clean the car.\nThen the house.', [])
})

test('the message is ready to write under a mouse, and waits for a finger to touch it', () => {
  composer()
  expect(document.activeElement).toBe(screen.getByLabelText('Message'))
  cleanup()
  vi.spyOn(window, 'matchMedia').mockImplementation(
    (query) => ({ matches: query === '(pointer: coarse)', media: query }) as MediaQueryList,
  )
  composer()
  expect(document.activeElement).not.toBe(screen.getByLabelText('Message'))
})

test('while the agent works a message is still sent, to wait its turn, and the work can be stopped', async () => {
  const user = userEvent.setup()
  const on = { onAttach: vi.fn(), onPrompt: vi.fn(), onStop: vi.fn() }
  render(<Composer busy {...on} />)
  await user.type(screen.getByLabelText('Message'), 'Wax it too.{Enter}')
  expect(on.onPrompt).toHaveBeenCalledWith('Wax it too.', [])
  expect((screen.getByRole('button', { name: 'Send' }) as HTMLButtonElement).disabled).toBe(true)
  await user.click(screen.getByRole('button', { name: 'Stop' }))
  expect(on.onStop).toHaveBeenCalledTimes(1)
})

test('what is written to a session waits for it, and is gone once sent', async () => {
  const user = userEvent.setup()
  const on = { onAttach: vi.fn(), onPrompt: vi.fn(), onStop: vi.fn() }
  const first = render(<Composer session="a1" busy={false} {...on} />)
  await user.type(screen.getByLabelText('Message'), 'Clean the car.')
  first.unmount()

  const other = render(<Composer session="b2" busy={false} {...on} />)
  expect((screen.getByLabelText('Message') as HTMLTextAreaElement).value).toBe('')
  other.unmount()

  const again = render(<Composer session="a1" busy={false} {...on} />)
  expect((screen.getByLabelText('Message') as HTMLTextAreaElement).value).toBe('Clean the car.')
  await user.type(screen.getByLabelText('Message'), '{Enter}')
  expect(on.onPrompt).toHaveBeenCalledWith('Clean the car.', [])
  again.unmount()

  render(<Composer session="a1" busy={false} {...on} />)
  expect((screen.getByLabelText('Message') as HTMLTextAreaElement).value).toBe('')
})

test('while the conversation loads a message is written but not sent', async () => {
  const user = userEvent.setup()
  const on = { onAttach: vi.fn(), onPrompt: vi.fn(), onStop: vi.fn() }
  const { rerender } = render(<Composer busy={false} loading {...on} />)
  await user.type(screen.getByLabelText('Message'), 'Clean the car.{Enter}')
  expect(on.onPrompt).not.toHaveBeenCalled()
  expect((screen.getByRole('button', { name: 'Send' }) as HTMLButtonElement).disabled).toBe(true)

  rerender(<Composer busy={false} {...on} />)
  await user.click(screen.getByRole('button', { name: 'Send' }))
  expect(on.onPrompt).toHaveBeenCalledWith('Clean the car.', [])
})
