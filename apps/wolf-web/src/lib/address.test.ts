import { expect, test } from 'vitest'
import { addressOf, readAddress } from '@/lib/address'

test('an address names a project and a session, whatever their names hold', () => {
  for (const named of [{}, { project: 'car' }, { project: 'my car.v2', session: 'a1' }, { project: 'a/b?', session: '#1' }, { project: null }]) {
    expect(readAddress(addressOf(named))).toEqual({ project: undefined, session: undefined, ...named })
  }
  expect(readAddress(addressOf({ board: 'control' }))).toEqual({ board: 'control' })
  expect(addressOf({ project: 'my car', session: 'a1' })).toBe('/my%20car/a1')
  expect(addressOf({ session: 'a1' })).toBe('/')
})

test('an address that cannot be read names nothing', () => {
  expect(readAddress('/%E0%A4%A')).toEqual({})
})
