import { expect, test } from 'vitest'
import { follow, say, SILENCE } from '@/lib/call/talk'

test('what the person says shows as it is made out, and stays once they are done', () => {
  const hearing = follow(SILENCE, { type: 'heard', text: 'how is the' })
  expect(hearing).toMatchObject({ hearing: 'how is the', lines: [] })
  const heard = follow(hearing, { type: 'heard', text: 'How is the car?', done: true })
  expect(heard).toMatchObject({ hearing: '', doing: 'thinking', lines: [{ by: 'me', text: 'How is the car?' }] })
})

test('a noise that was nothing leaves no line', () => {
  const noise = follow({ ...SILENCE, hearing: 'mm' }, { type: 'heard', text: '', done: true })
  expect(noise).toMatchObject({ hearing: '', lines: [] })
  expect(noise.doing).toBeUndefined()
})

test('an answer in several pieces is one line, and the next answer another', () => {
  const asked = follow(SILENCE, { type: 'thinking', tool: '' })
  expect(asked.doing).toBe('thinking')
  const looking = follow(say(asked, 'It is clean.'), { type: 'thinking', tool: 'read_session' })
  const answered = say(looking, 'Almost.')
  expect(answered.lines).toEqual([{ by: 'wolf', text: 'It is clean. Almost.' }])
  expect(answered.doing).toBe('read_session')
  expect(follow(answered, { type: 'answered' }).doing).toBeUndefined()
  const news = say(follow(answered, { type: 'thinking' }), 'A session ended.')
  expect(news.lines.map((line) => 'text' in line && line.text)).toEqual(['It is clean. Almost.', 'A session ended.'])
})

test('a long call keeps only the last of what was said', () => {
  let talk = SILENCE
  for (let at = 0; at < 100; at++) talk = follow(talk, { type: 'heard', text: `line ${at}`, done: true })
  expect(talk.lines).toHaveLength(60)
  expect(talk.lines.at(-1)).toEqual({ by: 'me', text: 'line 99' })
})
