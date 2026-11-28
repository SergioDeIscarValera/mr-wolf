import { afterEach, expect, test, vi } from 'vitest'
import { language, said, t } from '@/lib/i18n'

afterEach(() => vi.unstubAllGlobals())

const browser = (asked: string) => vi.stubGlobal('navigator', { language: asked })

test('the screen speaks the language of the browser when it knows it, and English when not', () => {
  browser('es-ES')
  expect([language(), t('composer.send')]).toEqual(['es', 'Enviar'])
  browser('es')
  expect(t('permission.allow')).toBe('Permitir')
  browser('fr-FR')
  expect([language(), t('composer.send')]).toEqual(['en', 'Send'])
})

test('a sentence takes the names it is given', () => {
  browser('en-GB')
  expect(t('confirm.bin.title', { name: 'car' })).toBe('Move car to the bin?')
  browser('es-MX')
  expect(t('question.count', { answered: 1, total: 2 })).toBe('1 de 2 contestadas')
})

test('a name from elsewhere is only said when the screen has words for it', () => {
  browser('es-ES')
  expect(said('problem.wrong_password')).toBe('Esa no es la contraseña.')
  expect(said('level.High')).toBe('Alto')
  expect(said('problem.engine_failed')).toBeUndefined()
  expect(said('level.Turbo')).toBeUndefined()
})

test('no component writes its own sentences: they all come from the dictionary', () => {
  const sources = import.meta.glob('../components/*.tsx', { query: '?raw', import: 'default', eager: true })
  for (const [file, source] of Object.entries(sources as Record<string, string>)) {
    if (file.endsWith('.test.tsx') || file.endsWith('Logo.tsx')) continue
    // Text between tags, or a label written as a plain string, that reads like words. The
    // arrow of a function is not the end of a tag.
    const written = source.match(/(?<!=)>\s*[A-Z][a-z]+[a-z ,.'?]*\s*<|(aria-label|title|placeholder)="[A-Z][^"]*"/g)
    expect(written ?? [], file).toEqual([])
  }
})
