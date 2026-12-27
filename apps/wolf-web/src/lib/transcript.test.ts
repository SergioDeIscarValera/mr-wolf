import { expect, test } from 'vitest'
import type { Frame } from '@/contracts.gen'
import { add, transcript } from '@/lib/transcript'

const frames = (...events: Frame['event'][]): Frame[] =>
  events.map((event, index) => ({ seq: index + 1, event }))

test('a call and a result cut short say where the rest of each is', () => {
  const call = { type: 'tool.call', call_id: 'c1', tool: 'Write', input: { content: 'a…' } } as const
  const result = { type: 'tool.result', call_id: 'c1', output: 'b…' } as const
  const whole = { type: 'tool.call', call_id: 'c2', tool: 'Bash', input: { command: 'ls' } } as const
  const { items } = transcript([
    { seq: 1, event: call, cut: true },
    { seq: 2, event: whole },
    { seq: 3, event: result, cut: true },
  ])
  expect(items).toEqual([
    { kind: 'tool', seq: 1, call, result, cut: [1, 3] },
    { kind: 'tool', seq: 2, call: whole },
  ])
})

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
    queue: [],
    versions: {},
    aside: {},
    inner: {},
    tasks: [],
    gauges: {},
    items: [
      { kind: 'prompt', seq: 1, text: 'List the files.', media: [], sender: '' },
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

test('files travel with a prompt, and the agent hands over its own', () => {
  const shot = { mime: 'image/png', id: 'm1', name: 'dent.png', size: 3 }
  const pdf = { mime: 'application/pdf', id: 'm2', name: 'invoice.pdf', size: 4 }
  const seen = transcript(
    frames(
      { type: 'prompt', text: 'Can this be fixed?', media: [shot] },
      { type: 'media', media: [pdf], note: 'The invoice.' },
    ),
  )
  expect(seen.items).toEqual([
    { kind: 'prompt', seq: 1, text: 'Can this be fixed?', media: [shot], sender: '' },
    { kind: 'media', seq: 2, media: [pdf], note: 'The invoice.' },
  ])
})

test('a prompt from another session keeps the name of who asks', () => {
  const seen = transcript(frames({ type: 'prompt', text: 'Is it clean?', sender: 'Fix the tap' }))
  expect(seen.items[0]).toMatchObject({ kind: 'prompt', text: 'Is it clean?', sender: 'Fix the tap' })
  expect(seen.busy).toBe(true)
})

test('an agent that works with nobody asking is busy until that turn ends', () => {
  const alone = frames({ type: 'text', text: 'The render finished.' })
  expect(transcript(alone).busy).toBe(true)
  const ended = frames(alone[0].event, { type: 'turn.finished', outcome: 'completed' })
  expect(transcript(ended).busy).toBe(false)
})

test('a command the agent hands over is an item of its own, even with the tools out of sight', () => {
  const seen = transcript(
    frames(
      { type: 'prompt', text: 'Install jq.' },
      { type: 'command.suggested', command: 'sudo apt install jq', note: 'It needs root.' },
      { type: 'turn.finished', outcome: 'completed' },
    ),
  )
  expect(seen.items[1]).toEqual({ kind: 'command', seq: 2, command: 'sudo apt install jq', note: 'It needs root.' })
})

test('the work is timed from what began it, through all it does, until its turn ends', () => {
  const said: Frame[] = [
    { seq: 1, at: 100, event: { type: 'prompt', text: 'Wash the car.' } },
    { seq: 2, at: 130, event: { type: 'tool.call', call_id: 'c1', tool: 'Bash', input: {} } },
    { seq: 3, at: 190, event: { type: 'text', text: 'Washed.' } },
  ]
  expect(transcript(said).since).toBe(100)
  const ended = [...said, { seq: 4, at: 200, event: { type: 'turn.finished', outcome: 'completed' } } as const]
  expect(transcript(ended).since).toBeUndefined()
  const alone = [...ended, { seq: 5, at: 900, event: { type: 'text', text: 'The render finished.' } } as const]
  expect(transcript(alone).since).toBe(900)
})

test('work in a transcript kept before frames had a time is not timed', () => {
  expect(transcript(frames({ type: 'prompt', text: 'Wash the car.' })).since).toBeUndefined()
})

const AGENT = { type: 'tool.call', call_id: 'c1', tool: 'Agent', input: { prompt: 'Count the files.' } } as const

test('what a sub-agent says and does is kept apart, by the call that set it going', () => {
  const seen = transcript(
    frames(
      { type: 'prompt', text: 'Count the files.' },
      AGENT,
      { type: 'tool.call', call_id: 'c2', tool: 'Bash', input: { command: 'ls' }, parent: 'c1' },
      { type: 'tool.result', call_id: 'c2', output: 'a b', parent: 'c1' },
      { type: 'text', text: 'Two files.', parent: 'c1' },
      { type: 'tool.result', call_id: 'c1', output: 'Two files.' },
      { type: 'turn.finished', outcome: 'completed' },
      { type: 'text', text: 'One more.', parent: 'c1' },
    ),
  )
  expect(seen.items.map(({ kind }) => kind)).toEqual(['prompt', 'tool'])
  expect(seen.inner.c1).toMatchObject([
    { kind: 'tool', call: { call_id: 'c2' }, result: { output: 'a b' } },
    { kind: 'text', text: 'Two files.' },
    { kind: 'text', text: 'One more.' },
  ])
  // A sub-agent still at work after the turn is not its agent at work.
  expect(seen.busy).toBe(false)
})

test('a task is followed from its start to its end, told twice or once', () => {
  const said: Frame[] = [
    { seq: 1, at: 10, event: { type: 'task.started', task_id: 'a1', kind: 'agent', description: 'Count', call_id: 'c1', agent: 'general-purpose' } },
    { seq: 2, at: 12, event: { type: 'task.progress', task_id: 'a1', activity: 'Running ls', tokens: 900, tools: 1 } },
    { seq: 3, at: 15, event: { type: 'task.finished', task_id: 'a1', outcome: 'completed' } },
    { seq: 4, at: 16, event: { type: 'task.finished', task_id: 'a1', outcome: 'completed', summary: 'Two files.' } },
    { seq: 5, at: 20, event: { type: 'task.started', task_id: 'b1', kind: 'command', description: 'Sleep' } },
  ]
  expect(transcript(said).tasks).toEqual([
    {
      id: 'a1',
      call: 'c1',
      kind: 'agent',
      description: 'Count',
      agent: 'general-purpose',
      started: 10,
      ended: 15,
      outcome: 'completed',
      activity: 'Running ls',
      tokens: 900,
      tools: 1,
      summary: 'Two files.',
    },
    { id: 'b1', kind: 'command', description: 'Sleep', agent: '', started: 20, activity: '', tokens: 0, tools: 0, summary: '' },
  ])
})

test('a task ends with the engine that ran it, though nothing told its end', () => {
  const { tasks } = transcript([
    { seq: 1, at: 10, event: { type: 'task.started', task_id: 'a1', kind: 'agent', description: 'Count' } },
    { seq: 2, at: 12, event: { type: 'task.finished', task_id: 'a1', outcome: 'completed' } },
    { seq: 3, at: 15, event: { type: 'task.started', task_id: 'b1', kind: 'agent', description: 'Sleep' } },
    { seq: 4, at: 90, event: { type: 'session.started', session_id: 's1', engine: 'claude', model: 'haiku' } },
  ])
  expect(tasks.map(({ id, outcome, ended }) => [id, outcome, ended])).toEqual([
    ['a1', 'completed', 12],
    ['b1', 'stopped', 90],
  ])
})

test('the context of the agent and of each sub-agent is the last one told', () => {
  const seen = transcript(
    frames(
      { type: 'context', used: 30, limit: 100, model: 'claude-opus-5-5' },
      { type: 'context', used: 20, limit: 200, model: 'claude-haiku-4-5', parent: 'c1' },
      { type: 'context', used: 50, limit: 100, model: 'claude-opus-5-5' },
    ),
  )
  expect(seen.context).toEqual({ used: 50, limit: 100, model: 'claude-opus-5-5' })
  expect(seen.gauges).toEqual({ c1: { used: 20, limit: 200, model: 'claude-haiku-4-5' } })
})

test('frames that touch no sub-agent and no task leave theirs as they were', () => {
  const before = transcript(frames(AGENT, { type: 'text', text: 'Hi.', parent: 'c1' }))
  const after = add(before, [{ seq: 3, event: { type: 'text', text: 'Done.' } }])
  expect(after.inner).toBe(before.inner)
  expect(after.tasks).toBe(before.tasks)
})

test('a message said during the work waits apart until the agent takes it in', () => {
  const said = frames(
    { type: 'prompt', text: 'Wash the car.' },
    { type: 'text', text: 'Washing.' },
    { type: 'prompt', text: 'Wax it too.', id: 'q1', queued: true },
  )
  const waiting = transcript(said)
  expect(waiting).toMatchObject({ busy: true, queue: [{ seq: 3, text: 'Wax it too.', id: 'q1' }] })
  expect(waiting.items.map(({ seq }) => seq)).toEqual([1, 2])
  // Where it is taken in is where it reads: after what the agent said before it.
  const taken = add(waiting, [
    { seq: 4, event: { type: 'prompt.taken', prompt_id: 'q1' } },
    { seq: 5, event: { type: 'text', text: 'Waxed.' } },
  ])
  expect(taken.queue).toEqual([])
  expect(taken.items.map(({ seq }) => seq)).toEqual([1, 2, 3, 5])
})

test('a message taken in after the turn it waited behind starts the work again', () => {
  const ended = transcript(
    frames(
      { type: 'prompt', text: 'Wash the car.' },
      { type: 'prompt', text: 'Wax it too.', id: 'q1', queued: true },
      { type: 'turn.finished', outcome: 'completed' },
    ),
  )
  expect(ended).toMatchObject({ busy: false, queue: [{ id: 'q1' }] })
  const taken = add(ended, [{ seq: 4, event: { type: 'prompt.taken', prompt_id: 'q1' }, at: 100 }])
  expect(taken).toMatchObject({ busy: true, since: 100, queue: [] })
})

test('a message the agent stopped before taking in is marked as never delivered', () => {
  const seen = transcript(
    frames(
      { type: 'prompt', text: 'Wash the car.' },
      { type: 'prompt', text: 'Wax it too.', id: 'q1', queued: true },
      { type: 'turn.finished', outcome: 'failed', detail: 'It stopped.', dropped: ['q1'] },
    ),
  )
  expect(seen.queue).toEqual([])
  expect(seen.items).toMatchObject([
    { seq: 1 },
    { seq: 2, dropped: true },
    { kind: 'end', outcome: 'failed' },
  ])
})

const turn = (id: string, text: string, said: string): Frame['event'][] => [
  { type: 'prompt', text, id },
  { type: 'text', text: said },
  { type: 'turn.finished', outcome: 'completed' },
]

test('a prompt said again leaves what followed it aside, as a version of that point', () => {
  const seen = transcript(
    frames(
      ...turn('p1', 'Wash the car.', 'Washed.'),
      ...turn('p2', 'Wax it.', 'Waxed.'),
      { type: 'rewound', prompt_id: 'p2', left: 'engine-1' },
      ...turn('p3', 'Polish it.', 'Polished.'),
    ),
  )
  expect(seen.items.map((item) => (item.kind === 'prompt' || item.kind === 'text' ? item.text : item.kind))).toEqual([
    'Wash the car.',
    'Washed.',
    'Polish it.',
    'Polished.',
  ])
  expect(seen.versions).toEqual({ p2: ['p2', 'p3'], p3: ['p2', 'p3'] })
  expect(seen.aside.p2).toMatchObject([{ id: 'p2' }, { text: 'Waxed.' }])
})

test('a version brought back takes the place of the one shown, which is left aside in turn', () => {
  const edited = transcript(
    frames(
      ...turn('p1', 'Wash the car.', 'Washed.'),
      { type: 'rewound', prompt_id: 'p1' },
      ...turn('p2', 'Wax the car.', 'Waxed.'),
    ),
  )
  const back = add(edited, [{ seq: 8, event: { type: 'rewound', prompt_id: 'p2', restored: 'p1' } }])
  expect(back.items).toMatchObject([{ id: 'p1' }, { text: 'Washed.' }])
  expect(back.aside.p2).toMatchObject([{ id: 'p2' }, { text: 'Waxed.' }])
  expect(back.versions.p1).toEqual(['p1', 'p2'])
  // The next prompt is not a version of anything: it goes on from there.
  expect(add(back, frames(...turn('p4', 'Dry it.', 'Dry.'))).versions.p4).toBeUndefined()
})

test('a prompt keeps who said it, and one kept from before says nobody', () => {
  const { items } = transcript(frames({ type: 'prompt', text: 'Clean it.', author: 'm1' }, { type: 'prompt', text: 'Now.' }))
  expect(items.map((item) => item.kind === 'prompt' && item.author)).toEqual(['m1', undefined])
})
