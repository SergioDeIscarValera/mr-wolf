import { language } from '@/lib/i18n'

/** One formatter per language, made the first time it is asked for: making one costs far more than using it. */
export function cached<T>(make: (language: string) => T): () => T {
  let made: [string, T] | undefined
  return () => {
    const now = language()
    if (made?.[0] !== now) made = [now, make(now)]
    return made[1]
  }
}

const compactSmall = cached((lang) => new Intl.NumberFormat(lang, { notation: 'compact', maximumFractionDigits: 0 }))
const compactLarge = cached((lang) => new Intl.NumberFormat(lang, { notation: 'compact', maximumFractionDigits: 1 }))
const wholeFormat = cached((lang) => new Intl.NumberFormat(lang))
const percentSmall = cached((lang) => new Intl.NumberFormat(lang, { style: 'percent', maximumFractionDigits: 1 }))
const percentLarge = cached((lang) => new Intl.NumberFormat(lang, { style: 'percent', maximumFractionDigits: 0 }))
const dayFormat = cached((lang) => new Intl.DateTimeFormat(lang, { day: 'numeric', month: 'short' }))
const spanFormat = cached((lang) => new Intl.DateTimeFormat(lang, { day: 'numeric', month: 'short', year: 'numeric' }))
const momentFormat = cached((lang) => new Intl.DateTimeFormat(lang, { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }))
const weekdayFormat = cached((lang) => new Intl.DateTimeFormat(lang, { weekday: 'short' }))

export const compact = (value: number) => (value < 1000 ? compactSmall() : compactLarge()).format(value)

export const whole = (value: number) => wholeFormat().format(Math.round(value))

export const percent = (share: number) => (share < 0.1 ? percentSmall() : percentLarge()).format(share)

export const day = (seconds: number) => dayFormat().format(seconds * 1000)

/** From one day to another, saying once what both share. */
export const span = (from: number, to: number) => spanFormat().formatRange(from * 1000, to * 1000)

export const moment = (seconds: number) => momentFormat().format(seconds * 1000)

/** Monday first, as the week is lived where this is written. */
export const weekdays = () => Array.from({ length: 7 }, (_, index) => weekdayFormat().format(new Date(2024, 0, 1 + index)))

/** 0 for Monday through 6 for Sunday. */
export const weekday = (date: Date) => (date.getDay() + 6) % 7
