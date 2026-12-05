import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { TranscriptItem } from '@/components/TranscriptItem'
import type { Item } from '@/lib/transcript'

afterEach(cleanup)

const show = (item: Item) =>
  render(
    <TranscriptItem session="s1" item={item} answered={false} onAnswer={() => {}} onReply={() => {}} />,
  )

test('what another session says is a line that opens, not a message of the person', async () => {
  const text = 'Is it clean?\nThe second line.'
  show({ kind: 'prompt', seq: 1, text, media: [], sender: 'Fix the tap' })
  const line = screen.getByText('From the session “Fix the tap”').closest('summary')
  expect(line).toBeTruthy()
  expect(document.querySelector('pre')).toBeNull()
  await userEvent.click(line!)
  expect(document.querySelector('pre')?.textContent).toBe(text)
})

test('a message to another session shows its words, not the name of a tool', async () => {
  const input = { session: 'abc123', message: 'What is the plate?' }
  show({
    kind: 'tool',
    seq: 2,
    call: { type: 'tool.call', call_id: 'c1', tool: 'mcp__wolf__message_session', input },
    result: { type: 'tool.result', call_id: 'c1', output: 'Delivered.' },
  })
  expect(screen.getByText('Message to another session')).toBeTruthy()
  expect(screen.getByText('What is the plate?')).toBeTruthy()
  expect(screen.queryByText(/mcp__wolf/)).toBeNull()
})

test('the prompt of a job that came due is named as one', () => {
  show({ kind: 'prompt', seq: 1, text: 'Check the oil.', media: [], sender: 'Morning', job: true })
  expect(screen.getByText('Scheduled job “Morning”')).toBeTruthy()
  expect(screen.queryByText(/From the session/)).toBeNull()
})

test('a command handed over opens the terminal with it, or is copied where there is none', async () => {
  const user = userEvent.setup()
  const onTerminal = vi.fn()
  const item: Item = { kind: 'command', seq: 3, command: 'sudo apt install jq', note: 'It needs root.' }
  const { rerender } = render(
    <TranscriptItem session="s1" item={item} answered={false} onAnswer={() => {}} onReply={() => {}} onTerminal={onTerminal} />,
  )
  expect(screen.getByText('It needs root.')).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Open in the terminal' }))
  expect(onTerminal).toHaveBeenCalledWith('sudo apt install jq')

  rerender(<TranscriptItem session="s1" item={item} answered={false} onAnswer={() => {}} onReply={() => {}} />)
  expect(screen.queryByRole('button', { name: 'Open in the terminal' })).toBeNull()
  const writeText = vi.fn(async () => {})
  vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText } })
  await user.click(screen.getByRole('button', { name: 'Copy' }))
  expect(writeText).toHaveBeenCalledWith('sudo apt install jq')
  expect(await screen.findByRole('button', { name: 'Copied' })).toBeTruthy()
  vi.unstubAllGlobals()
})
