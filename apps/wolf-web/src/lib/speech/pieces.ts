import { language } from '@/lib/i18n'

type Language = ReturnType<typeof language>

/** The first piece is the one somebody waits for. */
const SOON = 60
/** Each of the rest is made while the one before is heard, and the longer it is the more memory it takes. */
const LONG = 120
const LONGEST = 200
/** Where somebody would take a breath: after a mark, or before what joins two clauses. */
const OPENING = new RegExp(`^.{20,${SOON}}?(?:[,;:]\\s|\\s(?=(?:y|pero|porque|and|but|because)\\s))`)
const PART = new RegExp(`.{1,${LONGEST}}(?:\\s|$)|.{1,${LONGEST}}`, 'g')
const UNSAID = 'pre, button'
const BLOCK = 'p, li, ul, ol, h1, h2, h3, h4, h5, h6, blockquote, div, table, tr, br, hr'
const CELL = 'td, th'
const ENDED = /[.!?…:;]$/

const COMMON: Record<Language, RegExp> = {
  en: /\b(the|of|and|to|is|it|in|for|with|that|this|are|you|not)\b/gi,
  es: /\b(el|la|los|las|de|que|y|en|un|una|por|con|es|se|del|no)\b/gi,
}

/** The language a text is written in, by its commonest words; the one of the screen when it has none. */
export function languageOf(text: string): Language {
  const count = (one: Language) => text.match(COMMON[one])?.length ?? 0
  const [en, es] = [count('en'), count('es')]
  return en === es ? language() : en > es ? 'en' : 'es'
}

function read(node: Node, lines: string[]): string[] {
  for (const child of node.childNodes) {
    if (!(child instanceof Element)) {
      lines[lines.length - 1] += child.textContent
      continue
    }
    if (child.matches(UNSAID)) continue
    const apart = child.matches(BLOCK)
    if (apart) lines.push('')
    read(child, lines)
    if (apart) lines.push('')
    if (child.matches(CELL)) lines[lines.length - 1] += ', '
  }
  return lines
}

function* sentences(line: string): Generator<string> {
  const said = line.replace(/\s+/g, ' ').replace(/[\s,]+$/, '').trim()
  if (!said) return
  for (const { segment } of new Intl.Segmenter(undefined, { granularity: 'sentence' }).segment(ENDED.test(said) ? said : `${said}.`))
    yield* segment.match(PART) ?? []
}

/** What a message drawn on the page says, without its code, in the pieces it is said in. */
export function piecesOf(message: Element): string[] {
  const pieces: string[] = []
  const said = read(message, ['']).flatMap((line) => [...sentences(line)])
  const opening = (said[0]?.length > SOON && said[0].match(OPENING)?.[0]) || ''
  if (opening) said.splice(0, 1, opening.replace(/(?<![,;:])\s$/, ', '), said[0].slice(opening.length))
  for (const sentence of said) {
    const last = pieces.length - 1
    const room = last > 0 ? LONG : SOON
    if (last >= 0 && pieces[last].length + sentence.length < room) pieces[last] += ` ${sentence.trim()}`
    else pieces.push(sentence.trim())
  }
  return pieces
}
