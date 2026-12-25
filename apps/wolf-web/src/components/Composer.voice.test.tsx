import { act, cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { Composer } from '@/components/Composer'
import { dictate, type Listener } from '@/lib/voice/dictate'

vi.mock('@/lib/voice/dictate', () => ({ dictate: vi.fn() }))
vi.mock('@/lib/voice/microphone', () => ({ hasMicrophone: () => true }))

let on: Listener
const [finish, cancel] = [vi.fn(), vi.fn()]
beforeEach(() => {
  // jsdom draws nothing: the wave has no surface here.
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
  vi.mocked(dictate).mockImplementation((listener) => {
    on = listener
    return { finish, cancel }
  })
})
afterEach(cleanup)

const field = () => screen.getByLabelText<HTMLTextAreaElement>('Message')
const press = (name: string) => userEvent.click(screen.getByRole('button', { name }))

async function speaking() {
  const onPrompt = vi.fn()
  render(<Composer voice session="s1" busy={false} onAttach={vi.fn()} onPrompt={onPrompt} onStop={vi.fn()} />)
  await press('Say it')
  act(() => on.onOpen())
  return onPrompt
}

test('one button takes the voice while there is nothing to send, and sends once there is', async () => {
  const onPrompt = vi.fn()
  render(<Composer voice busy={false} onAttach={vi.fn()} onPrompt={onPrompt} onStop={vi.fn()} />)
  expect(screen.queryByRole('button', { name: 'Send' })).toBeNull()
  await userEvent.type(field(), 'Clean the car.')
  expect(screen.queryByRole('button', { name: 'Say it' })).toBeNull()
  await userEvent.dblClick(screen.getByRole('button', { name: 'Send' }))
  expect(onPrompt).toHaveBeenCalledOnce()
  expect(screen.getByRole('button', { name: 'Say it' })).toBeTruthy()
  expect(dictate).not.toHaveBeenCalled()
})

test('what is said is written as it is heard, and sent once it is whole', async () => {
  const onPrompt = await speaking()
  act(() => on.onText('clean the'))
  expect(field().value).toBe('clean the')
  await press('Send what I said')
  expect(finish).toHaveBeenCalled()
  expect(onPrompt).not.toHaveBeenCalled()
  act(() => on.onDone('clean the car.'))
  expect(onPrompt).toHaveBeenCalledExactlyOnceWith('clean the car.', [])
  expect(field().value).toBe('')
})

test('what is said can stay written, to read over before it goes', async () => {
  const onPrompt = await speaking()
  await press('Write it down, to read it over')
  act(() => on.onDone('Clean the car.'))
  expect(field().value).toBe('Clean the car.')
  expect(field().readOnly).toBe(false)
  expect(onPrompt).not.toHaveBeenCalled()
})

test('forgotten, nothing of it stays', async () => {
  await speaking()
  act(() => on.onText('clean the'))
  await userEvent.keyboard('{Escape}')
  expect(cancel).toHaveBeenCalled()
  expect(field().value).toBe('')
})

test('one cut short leaves what it heard, says why and is never sent', async () => {
  const onPrompt = await speaking()
  act(() => on.onText('Clean the'))
  await press('Send what I said')
  act(() => on.onFail('lost'))
  expect(field().value).toBe('Clean the')
  expect(screen.getByRole('alert').textContent).toContain('What I got is written down')
  expect(onPrompt).not.toHaveBeenCalled()
})

test('whoever leaves the chat while speaking closes the microphone and finds it written', async () => {
  await speaking()
  act(() => on.onText('Clean the'))
  cleanup()
  expect(cancel).toHaveBeenCalled()
  render(<Composer voice session="s1" busy={false} onAttach={vi.fn()} onPrompt={vi.fn()} onStop={vi.fn()} />)
  expect(field().value).toBe('Clean the')
})

test('what the terminal puts in the message while somebody speaks goes before what they say', async () => {
  const chat = (draft?: { text: string; n: number }) => (
    <Composer voice busy={false} draft={draft} onAttach={vi.fn()} onPrompt={vi.fn()} onStop={vi.fn()} />
  )
  const { rerender } = render(chat())
  await press('Say it')
  act(() => on.onOpen())
  rerender(chat({ text: 'exit code 1', n: 1 }))
  act(() => on.onDone('What is this?'))
  expect(field().value).toMatch(/^exit code 1\s+What is this\?$/)
})

test('a server that hears nobody offers no microphone', () => {
  render(<Composer busy={false} onAttach={vi.fn()} onPrompt={vi.fn()} onStop={vi.fn()} />)
  expect(screen.queryByRole('button', { name: 'Say it' })).toBeNull()
})
