import { expect, test } from 'vitest'
import type { SessionInfo } from '@/contracts.gen'
import { moved, ordered } from '@/lib/order'

const at = (active_at: number) => ({ id: `s${active_at}`, project: '', state: 'idle', active_at }) as SessionInfo
const project = (name: string, pinned = false, ...sessions: SessionInfo[]) => ({ name, pinned, sessions })
const names = (list: { name: string }[]) => list.map(({ name }) => name)

const projects = [project('van', false, at(5)), project('Car', false, at(9), at(1)), project('boat'), project('house', true, at(2))]

test('the projects are listed by their last word, by name or by hand, the pinned ones first', () => {
  expect(names(ordered(projects, 'alphabet', []))).toEqual(['house', 'boat', 'Car', 'van'])
  expect(names(ordered(projects, 'activity', []))).toEqual(['house', 'Car', 'van', 'boat'])
  expect(names(ordered(projects, 'manual', ['van', 'house', 'Car']))).toEqual(['house', 'van', 'Car', 'boat'])
})

test('a project the hand never placed goes after the placed ones, by name', () => {
  const more = [...projects, project('attic')]
  expect(names(ordered(more, 'manual', ['van']))).toEqual(['house', 'van', 'attic', 'boat', 'Car'])
})

test('a project moved onto another takes its place, going up or going down', () => {
  expect(moved(['a', 'b', 'c', 'd'], 'a', 'c')).toEqual(['b', 'c', 'a', 'd'])
  expect(moved(['a', 'b', 'c', 'd'], 'd', 'b')).toEqual(['a', 'd', 'b', 'c'])
  expect(moved(['a', 'b'], 'a', 'gone')).toEqual(['a', 'b'])
})
