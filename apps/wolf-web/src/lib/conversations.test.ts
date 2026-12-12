import { expect, test } from 'vitest'
import { Conversations } from '@/lib/conversations'
import { EMPTY } from '@/lib/transcript'

const said = (last: number) => ({ ...EMPTY, last })

test('the conversation read longest ago goes first once there are too many', () => {
  const kept = new Conversations(2)
  kept.keep('a1', said(1))
  kept.keep('b2', said(2))
  kept.keep('a1', said(3))
  kept.keep('c3', said(4))
  expect([kept.get('a1')?.last, kept.get('b2'), kept.get('c3')?.last]).toEqual([3, undefined, 4])
  kept.forget('a1')
  expect(kept.get('a1')).toBeUndefined()
})
