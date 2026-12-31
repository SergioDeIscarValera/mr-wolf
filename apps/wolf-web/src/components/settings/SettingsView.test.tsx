import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { SettingsView } from '@/components/settings/SettingsView'
import type { DeploymentSettings, Options, SettingsChange, UsageStatus } from '@/contracts.gen'
import { Crew } from '@/hooks/usePeople'
import { api } from '@/lib/api'
import { tell } from '@/lib/settings/told'

const SETTINGS: DeploymentSettings = {
  limits: { five_hour: { limit: 0.8 }, seven_day: { limit: 0.7, head_start: 0.2 } },
  hears: { on: false, state: 'absent', megabytes: 640, fetched: 0 },
  speaks: { on: true, state: 'ready', megabytes: 140, fetched: 0 },
  model: 'opus',
  effort: 'high',
  levels: [
    { name: 'Low', model: 'haiku', effort: 'medium' },
    { name: 'High', model: 'opus', effort: 'high' },
  ],
  calls: true,
  call_model: 'haiku',
  call_effort: 'low',
  permissions: 'auto',
  coauthor: true,
  terminal: true,
  browser: '',
  idle_seconds: 90,
  changed: false,
}
const OPTIONS: Options = {
  models: [
    { id: 'haiku', name: 'Haiku 5.5', efforts: ['low', 'medium'] },
    { id: 'opus', name: 'Opus 5.5', efforts: ['medium', 'high', 'max'] },
    { id: 'old', name: 'Haiku 4.5', efforts: [] },
  ],
  model: 'opus',
  effort: 'high',
  levels: SETTINGS.levels,
}
const USAGE: UsageStatus = {
  usage: { windows: { five_hour: { used: 0.3 }, seven_day: { used: 0.46, resets_at: Date.now() / 1000 + 6 * 86_400 } } },
  limits: {},
  ceilings: {},
}

let held: DeploymentSettings
const sent = vi.fn()

beforeEach(() => {
  Element.prototype.hasPointerCapture ??= () => false
  Element.prototype.scrollIntoView ??= () => {}
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} })
  held = SETTINGS
  sent.mockClear()
  vi.spyOn(api, 'github').mockResolvedValue({ state: 'disconnected' })
  vi.spyOn(api, 'settings').mockImplementation(async () => held)
  vi.spyOn(api, 'changeSettings').mockImplementation(async (change: SettingsChange) => {
    sent(change)
    return held
  })
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

test('a limit is sent once its slider is let go, with the pace the window had', async () => {
  const user = userEvent.setup()
  render(<SettingsView usage={USAGE} />)
  const week = within(await screen.findByRole('group', { name: 'Every week' }))
  act(() => week.getByRole('slider', { name: 'Limit' }).focus())
  await user.keyboard('{ArrowRight}')
  expect(sent).toHaveBeenLastCalledWith({ limits: { seven_day: { limit: 0.71, head_start: 0.2 } } })
})

test('a window is given little by little from an hour or a day on, or all at once', async () => {
  const user = userEvent.setup()
  render(<SettingsView usage={USAGE} />)
  const hours = within(await screen.findByRole('group', { name: 'Every 5 hours' }))
  expect(hours.queryByRole('slider', { name: 'At the start' })).toBeNull()
  await user.click(hours.getByRole('radio', { name: 'Little by little' }))
  expect(sent).toHaveBeenLastCalledWith({ limits: { five_hour: { limit: 0.8, head_start: 0.2 } } })
  await user.click(within(screen.getByRole('group', { name: 'Every week' })).getByRole('radio', { name: 'All at once' }))
  expect(sent).toHaveBeenLastCalledWith({ limits: { seven_day: { limit: 0.7, head_start: null } } })
})

test('what is free at the start is set as a share of the account, up to the limit', async () => {
  const user = userEvent.setup()
  render(<SettingsView usage={USAGE} />)
  const week = within(await screen.findByRole('group', { name: 'Every week' }))
  const head = week.getByRole('slider', { name: 'At the start' })
  expect([head.ariaValueNow, head.ariaValueMax]).toEqual(['14', '70'])
  act(() => head.focus())
  await user.keyboard('{End}')
  expect(sent).toHaveBeenLastCalledWith({ limits: { seven_day: { limit: 0.7, head_start: 1 } } })
})

test('a window spent past what is allowed says when the sessions may go on', async () => {
  render(<SettingsView usage={USAGE} />)
  const week = within(await screen.findByRole('group', { name: 'Every week' }))
  expect(week.getByText(/^Sessions stopped until \w+/)).toBeTruthy()
  expect(week.getByText('Allowed').parentElement?.textContent).toContain('24%')
  const hours = within(screen.getByRole('group', { name: 'Every 5 hours' }))
  expect(hours.getByText('For you').parentElement?.textContent).toContain('20%')
  expect(hours.queryByText(/stopped/)).toBeNull()
})

test('a speech model is followed as it arrives, and tried again when it does not', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
  render(<SettingsView usage={USAGE} />)
  const hears = await screen.findByRole('switch', { name: 'Dictation' })
  held = { ...SETTINGS, hears: { on: true, state: 'fetching', megabytes: 640, fetched: 0.25 } }
  await user.click(hears)
  expect(sent).toHaveBeenLastCalledWith({ hears: true })
  expect(await screen.findByText(/160 of 640 MB/)).toBeTruthy()

  held = { ...SETTINGS, hears: { on: true, state: 'failed', megabytes: 640, fetched: 0.25 } }
  await act(() => vi.advanceTimersByTimeAsync(1000))
  await user.click(await screen.findByRole('button', { name: 'Try again' }))
  expect(sent).toHaveBeenCalledTimes(2)

  // With nothing on its way, nothing more is asked for.
  const asked = vi.mocked(api.settings).mock.calls.length
  await act(() => vi.advanceTimersByTimeAsync(5000))
  expect(api.settings).toHaveBeenCalledTimes(asked)
})

test('what is set from another page shows once it is told, and what went wrong on this one stays', async () => {
  const user = userEvent.setup()
  vi.mocked(api.changeSettings).mockRejectedValueOnce(new Error('No room.'))
  const { unmount } = render(<SettingsView usage={USAGE} />)
  const aloud = await screen.findByRole('switch', { name: 'Read aloud' })
  await user.click(aloud)
  await screen.findByText('No room.')
  held = { ...SETTINGS, speaks: { ...SETTINGS.speaks, on: false } }
  act(() => void tell())
  await waitFor(() => expect(aloud.ariaChecked).toBe('false'))
  expect(screen.getByText('No room.')).toBeTruthy()

  unmount()
  tell()
  expect(api.settings).toHaveBeenCalledTimes(2)
})

test('the terminals are turned off only once the person says so again', async () => {
  const user = userEvent.setup()
  render(<SettingsView usage={USAGE} />)
  await user.click(await screen.findByRole('switch', { name: 'Terminal' }))
  expect(sent).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: 'Turn off' }))
  expect(sent).toHaveBeenLastCalledWith({ terminal: false })
})

test('what was set is undone whole, and only where something was', async () => {
  const user = userEvent.setup()
  const reset = vi.spyOn(api, 'resetSettings').mockResolvedValue(SETTINGS)
  held = { ...SETTINGS, changed: true }
  render(<SettingsView usage={USAGE} />)
  await user.click(await screen.findByRole('button', { name: 'Undo all changes' }))
  await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Undo all changes' }))
  await waitFor(() => expect(screen.queryByRole('button', { name: 'Undo all changes' })).toBeNull())
  expect(reset).toHaveBeenCalledOnce()
})

test('a time set in the environment, and none of the offered, is still the one shown', async () => {
  render(<SettingsView usage={USAGE} />)
  expect((await screen.findByRole('combobox', { name: 'Let an idle session go after' })).textContent).toContain('1.5 minutes')
})

const picking = async (user: ReturnType<typeof userEvent.setup>, level: string, of: string, option: string) => {
  await user.click(within(await screen.findByRole('group', { name: level })).getByRole('combobox', { name: of }))
  await user.click(screen.getByRole('option', { name: option }))
}

test('the model behind a level is chosen among those that take an effort, with the nearest one', async () => {
  const user = userEvent.setup()
  render(<SettingsView options={OPTIONS} usage={USAGE} />)
  await user.click(within(await screen.findByRole('group', { name: 'Low' })).getByRole('combobox', { name: 'Model' }))
  expect(screen.getAllByRole('option').map((one) => one.textContent)).toEqual(['Haiku 5.5', 'Opus 5.5'])
  await user.keyboard('{Escape}')
  await picking(user, 'Low', 'Model', 'Opus 5.5')
  expect(sent).toHaveBeenLastCalledWith({ levels: [{ name: 'Low', model: 'opus', effort: 'medium' }, SETTINGS.levels[1]] })
})

test('new sessions follow the level they start on when what stands behind it changes', async () => {
  const user = userEvent.setup()
  render(<SettingsView options={OPTIONS} usage={USAGE} />)
  expect((await screen.findByRole('radio', { name: 'High' })).getAttribute('aria-checked')).toBe('true')
  await picking(user, 'High', 'Model', 'Haiku 5.5')
  const high = { model: 'haiku', effort: 'medium' }
  expect(sent).toHaveBeenLastCalledWith({ levels: [SETTINGS.levels[0], { name: 'High', ...high }], ...high })
  await user.click(screen.getByRole('radio', { name: 'Low' }))
  expect(sent).toHaveBeenLastCalledWith({ model: 'haiku', effort: 'medium' })
})

test('the calls are turned off with a switch, and who answers them goes with it', async () => {
  held = { ...SETTINGS, hears: { ...SETTINGS.hears, on: true } }
  const user = userEvent.setup()
  render(<SettingsView options={OPTIONS} usage={USAGE} />)
  await picking(user, 'Calls', 'Model', 'Opus 5.5')
  expect(sent).toHaveBeenLastCalledWith({ call_model: 'opus', call_effort: 'medium' })
  held = { ...held, calls: false }
  await user.click(screen.getByRole('switch', { name: 'Calls' }))
  expect(sent).toHaveBeenLastCalledWith({ calls: false })
  await waitFor(() => expect(screen.queryByRole('group', { name: 'Calls' })).toBeNull())
  expect(screen.getByRole('switch', { name: 'Calls' })).toHaveProperty('disabled', false)
})

test('no call can be wanted where it does not both hear and speak', async () => {
  render(<SettingsView options={OPTIONS} usage={USAGE} />)
  const calls = await screen.findByRole('switch', { name: 'Calls' })
  expect(calls).toHaveProperty('disabled', true)
  expect(calls.getAttribute('aria-checked')).toBe('false')
  expect(screen.getByText('They need dictation and reading aloud.')).toBeTruthy()
  expect(screen.queryByRole('group', { name: 'Calls' })).toBeNull()
})

test('a start that is none of the levels is said', async () => {
  held = { ...SETTINGS, model: '', effort: 'medium' }
  render(<SettingsView options={OPTIONS} usage={USAGE} />)
  expect(await screen.findByText('Now the default model, medium effort')).toBeTruthy()
})

test('what is of the deployment is neither shown nor asked for to whoever does not run it', async () => {
  const mia = { id: 'mia', name: 'Mia' }
  render(
    <Crew value={{ me: mia, people: [mia] }}>
      <SettingsView usage={USAGE} />
    </Crew>,
  )
  expect(screen.getAllByRole('region').map((one) => one.getAttribute('aria-label'))).toEqual(['GitHub'])
  expect(api.settings).not.toHaveBeenCalled()
})
