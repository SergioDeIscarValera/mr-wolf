import { language, t } from '@/lib/i18n'

/** A day of the week by its cron number, 0 and 7 both Sunday, as the reader's language names it. */
const weekday = (day: number) =>
  // The fourth of January 1970 was a Sunday.
  new Intl.DateTimeFormat(language(), { weekday: 'long', timeZone: 'UTC' }).format(
    Date.UTC(1970, 0, 4 + (day % 7)),
  )
const month = (day: number, month: number) =>
  new Intl.DateTimeFormat(language(), { day: 'numeric', month: 'long', timeZone: 'UTC' }).format(
    Date.UTC(1970, month - 1, day),
  )
const time = (hour: string, minute: string) => `${hour.padStart(2, '0')}:${minute.padStart(2, '0')}`
const number = (field: string) => /^\d+$/.test(field)
const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1)

/** The days a day-of-week field names, said in words, or nothing when it is not that simple. */
function days(field: string, at: string): string | undefined {
  const range = /^(\d)-(\d)$/.exec(field)
  if (range) return t('when.range', { from: weekday(+range[1]), to: weekday(+range[2]), time: at })
  if (number(field)) return t('when.weekly', { day: weekday(+field), time: at })
  if (!/^\d(,\d)+$/.test(field)) return undefined
  const names = field.split(',').map((day) => weekday(+day))
  const list = new Intl.ListFormat(language(), { type: 'conjunction' }).format(names)
  return t('when.days', { days: capital(list), time: at })
}

/**
 * A schedule as a person would say it. The common ones only: anything else comes back as it
 * was written, which is still right.
 */
export function describe(schedule: string, moment: (at: number) => string): string {
  const once = Date.parse(schedule)
  if (!Number.isNaN(once) && schedule.includes('T')) return t('when.once', { when: moment(once / 1000) })
  const fields = schedule.trim().split(/\s+/)
  if (fields.length !== 5) return schedule
  const [minute, hour, day, monthOf, dayOfWeek] = fields
  const every = (field: string) => /^\*\/(\d+)$/.exec(field)?.[1]
  const rest = (...from: string[]) => from.every((field) => field === '*')

  if (rest(hour, day, monthOf, dayOfWeek)) {
    if (minute === '*') return t('when.minute')
    if (every(minute)) return t('when.minutes', { count: every(minute)! })
    if (number(minute)) return t('when.hourly', { minute: minute.padStart(2, '0') })
  }
  if (number(minute) && every(hour) && rest(day, monthOf, dayOfWeek))
    return t('when.hours', { count: every(hour)! })
  if (!number(minute) || !number(hour)) return schedule
  const at = time(hour, minute)
  if (rest(day, monthOf, dayOfWeek)) return t('when.daily', { time: at })
  if (rest(day, monthOf)) return days(dayOfWeek, at) ?? schedule
  if (number(day) && rest(monthOf, dayOfWeek)) return t('when.monthly', { day, time: at })
  if (number(day) && number(monthOf) && dayOfWeek === '*')
    return t('when.yearly', { date: month(+day, +monthOf), time: at })
  return schedule
}
