import { afterEach, expect, test, vi } from 'vitest'
import { routes } from '@/lib/call/route'

afterEach(() => vi.unstubAllGlobals())

const found = (...labels: string[]) => {
  const devices = labels.map((label) => ({ kind: 'audioinput', label, deviceId: `id of ${label}` }))
  vi.stubGlobal('navigator', { mediaDevices: { enumerateDevices: async () => devices } })
  return routes()
}

test('a phone sounds by the ear or through the loudspeaker', async () => {
  expect(await found('Default', 'Speakerphone', 'Headset earpiece')).toEqual({
    loud: 'id of Speakerphone',
    quiet: 'id of Headset earpiece',
  })
})

test.each(['Wired headset', 'Bluetooth headset', 'USB audio'])('with a %s the phone is left to take it', async (worn) => {
  expect(await found('Default', 'Speakerphone', 'Headset earpiece', worn)).toMatchObject({ quiet: 'default' })
})

test.each([[['Default', 'Built-in Audio']], [['', '']], [['Default', 'Speakerphone']], [[]]])(
  'with %j there is nothing to choose',
  async (labels) => {
    expect(await found(...labels)).toBeUndefined()
  },
)
