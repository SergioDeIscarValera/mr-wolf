import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { TranscriptItem } from '@/components/TranscriptItem'
import { api } from '@/lib/api'
import type { Item, Said } from '@/lib/transcript'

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

const CUT: Item = {
  kind: 'tool',
  seq: 4,
  call: { type: 'tool.call', call_id: 'c1', tool: 'Bash', input: { command: 'cat plan.md' } },
  result: { type: 'tool.result', call_id: 'c1', output: 'The first…' },
  cut: [5],
}

test('a result cut short is read whole when its tool is opened, and not before', async () => {
  const frame = vi.spyOn(api, 'frame').mockResolvedValue({
    seq: 5,
    event: { type: 'tool.result', call_id: 'c1', output: 'The first and the last.' },
  })
  show(CUT)
  expect(frame).not.toHaveBeenCalled()
  await userEvent.click(screen.getByText('Bash'))
  expect(await screen.findByText('The first and the last.')).toBeTruthy()
  expect(frame.mock.calls).toEqual([['s1', 5]])
  expect(screen.queryByRole('status')).toBeNull()
})

test('a result that cannot be read whole says so beside what came of it', async () => {
  vi.spyOn(api, 'frame').mockRejectedValue(new Error('gone'))
  show(CUT)
  await userEvent.click(screen.getByText('Bash'))
  expect(await screen.findByText(/The rest could not be read/)).toBeTruthy()
  expect(screen.getByText('The first…')).toBeTruthy()
})

test('a permission says what the tool does and whose it is', () => {
  const request = { type: 'permission.request', request_id: 'r1', tool: 'mcp__claude-in-chrome__get_page_text', input: {} } as const
  show({ kind: 'permission', seq: 1, request, open: true })
  expect(screen.getByText('get page text')).toBeTruthy()
  expect(screen.getByText('claude in chrome')).toBeTruthy()
})

test('the prompt of a job that came due is named as one', () => {
  show({ kind: 'prompt', seq: 1, text: 'Check the oil.', media: [], sender: 'Morning', job: true })
  expect(screen.getByText('Scheduled job “Morning”')).toBeTruthy()
  expect(screen.queryByText(/From the session/)).toBeNull()
})

test('what a restart cut is said by the server, and not by the person', () => {
  show({ kind: 'prompt', seq: 1, text: '- Compose the violin part', media: [], sender: '', restart: true })
  expect(screen.getByText('The server restarted and cut')).toBeTruthy()
  expect(screen.getByText('- Compose the violin part')).toBeTruthy()
  expect(screen.queryByRole('button')).toBeNull()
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

test('a message says when it waits for the agent and when it never reached it', () => {
  const said: Said = { kind: 'prompt', seq: 3, text: 'Wax it too.', media: [], sender: '', id: 'q1' }
  render(<TranscriptItem session="s1" item={said} answered={false} onAnswer={() => {}} onReply={() => {}} queued />)
  expect(screen.getByText('Queued')).toBeTruthy()
  cleanup()
  show({ ...said, dropped: true })
  expect(screen.getByText('Not delivered: the agent stopped first')).toBeTruthy()
  cleanup()
  show(said)
  expect(screen.queryByText('Queued')).toBeNull()
})
