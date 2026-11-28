import { expect, test } from 'vitest'
import type { Frame } from '@/contracts.gen'
import { transcript } from '@/lib/transcript'

const frames = (...events: Frame['event'][]): Frame[] =>
  events.map((event, index) => ({ seq: index + 1, event }))

test('a result folds into its call and a completed turn leaves no trace', () => {
  const call = { type: 'tool.call', call_id: 'c1', tool: 'Bash', input: { command: 'ls' } } as const
  const result = { type: 'tool.result', call_id: 'c1', output: 'README.md' } as const
  const seen = transcript(
    frames(
      { type: 'prompt', text: 'List the files.' },
      { type: 'session.started', session_id: 's1', engine: 'claude', model: 'haiku' },
      call,
      result,
      { type: 'text', text: 'One file.' },
      { type: 'turn.finished', outcome: 'completed' },
    ),
  )
  expect(seen).toEqual({
    busy: false,
    model: 'haiku',
    last: 6,
    items: [
      { kind: 'prompt', seq: 1, text: 'List the files.' },
      { kind: 'tool', seq: 3, call, result },
      { kind: 'text', seq: 5, text: 'One file.' },
    ],
  })
})

test('a permission waits for an answer only while its turn runs', () => {
  const request = { type: 'permission.request', request_id: 'r1', tool: 'Bash', input: {} } as const
  const asked = frames({ type: 'prompt', text: 'Clean the car.' }, request)
  expect(transcript(asked)).toMatchObject({ busy: true, items: [{}, { open: true }] })

  const refused = { type: 'turn.finished', outcome: 'refused', detail: 'Over the limit.' } as const
  expect(transcript([...asked, { seq: 3, event: refused }])).toMatchObject({
    busy: false,
    items: [{}, { open: false }, { kind: 'end', outcome: 'refused', detail: 'Over the limit.' }],
  })
})

test('a question shows its answer once given, and stops waiting when its turn ends', () => {
  const asked: Frame['event'] = {
    type: 'question.request',
    request_id: 'q1',
    questions: [{ question: 'Cans or bottles?', header: 'Format', options: [{ label: 'Cans' }] }],
  }
  const open = transcript(frames({ type: 'prompt', text: 'Fill the basket.' }, asked))
  expect(open.items[1]).toMatchObject({ kind: 'question', open: true })

  const chosen = { 'Cans or bottles?': 'Cans' }
  const answered = transcript(
    frames({ type: 'prompt', text: 'Fill the basket.' }, asked, { type: 'question.answer', request_id: 'q1', answers: chosen }),
  )
  expect(answered.items[1]).toMatchObject({ kind: 'question', open: false, answers: chosen })

  const left = transcript(frames(asked, { type: 'turn.finished', outcome: 'cancelled' }))
  expect(left.items[0]).toMatchObject({ kind: 'question', open: false })
  expect(left.items[0]).not.toHaveProperty('answers')
})
