import { expect, test } from 'vitest'
import { languageOf, piecesOf } from '@/lib/speech/pieces'

const drawn = (html: string) => {
  const message = document.createElement('div')
  message.innerHTML = html
  return piecesOf(message)
}

test('what is said first is short, and the rest goes in pieces that take a while to hear', () => {
  const rest = Array.from({ length: 9 }, (_, at) => `This is the sentence number ${at} of the rest of it.`)
  const pieces = drawn(`<p>Done. It is out. ${rest.join(' ')}</p>`)
  expect(pieces[0]).toBe('Done. It is out.')
  expect(pieces.slice(1).join(' ')).toBe(rest.join(' '))
  expect(pieces.slice(1, -1).every(({ length }) => length > 60 && length < 120)).toBe(true)
})

test('a long first sentence is begun by its first clause, and one with none goes whole', () => {
  const [clause, after] = ['I read the logs of the server,', 'and the fault is in the connection with the database.']
  expect(drawn(`<p>${clause} ${after}</p>`)).toEqual([clause, after])
  expect(drawn('<p>The new version has been out since ten and the server of the car answers.</p>')).toEqual([
    'The new version has been out since ten,',
    'and the server of the car answers.',
  ])
  const whole = 'The fault is in the connection of the server with the database of the car.'
  expect(drawn(`<p>${whole}</p>`)).toEqual([whole])
})

test('code is not read, and each block ends as a sentence does', () => {
  const pieces = drawn(
    '<h3>Done</h3><p>Two   things <code>left</code>:</p><ul><li>the car<ul><li>and its seat</li></ul></li></ul>' +
      '<div><pre>rm -rf /</pre><button>Copy</button></div><table><tr><td>Lane</td><td>Green</td></tr></table>',
  )
  expect(pieces.join(' ')).toBe('Done. Two things left: the car. and its seat. Lane, Green.')
})

test('a sentence with no end is cut between words, and nothing of it is lost', () => {
  const long = 'word '.repeat(300).trim()
  const pieces = drawn(`<p>${long}</p><p>${'x'.repeat(900)}</p>`)
  expect(pieces.every(({ length }) => length <= 200)).toBe(true)
  expect(pieces.join('').replace(/[ .]/g, '')).toBe(long.replaceAll(' ', '') + 'x'.repeat(900))
})

test('a message with only code has nothing to say', () => {
  expect(drawn('<pre>ls</pre><p> </p>')).toEqual([])
})

test('a message is read in its own language, whichever the screen speaks', () => {
  expect(languageOf('He revisado los registros y el fallo está en la conexión.')).toBe('es')
  expect(languageOf('I read the logs and the fault is in the connection.')).toBe('en')
  expect(languageOf('OK.')).toBe('en')
})
