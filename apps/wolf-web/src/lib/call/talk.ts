import type { CallActed, CallOutput } from '@/contracts.gen'

export type Line = { by: 'me' | 'wolf'; text: string } | CallActed

/** What a call shows of what is being said in it. */
export interface Talk {
  lines: Line[]
  /** What the person is saying, as far as it was made out. */
  hearing: string
  /** What he does until all of his answer was heard: a tool by its name, or just thinking. */
  doing?: string
  /** Whether what he says next answers something else, and opens a line of its own. */
  turned: boolean
  speaking: boolean
}

export const SILENCE: Talk = { lines: [], hearing: '', turned: true, speaking: false }

export const THINKING = 'thinking'
/** Nobody reads further back than this while they talk. */
const KEPT = 60

const add = (talk: Talk, line: Line): Line[] => [...talk.lines, line].slice(-KEPT)

/** The talk once one more thing of it was told. */
export function follow(talk: Talk, told: CallOutput): Talk {
  switch (told.type) {
    case 'heard':
      if (!told.done) return { ...talk, hearing: told.text }
      if (!told.text) return { ...talk, hearing: '' }
      // At once: nobody is to wonder whether they were heard to the end.
      return { ...talk, hearing: '', doing: THINKING, lines: add(talk, { by: 'me', text: told.text }) }
    case 'thinking':
      return { ...talk, doing: told.tool || THINKING, turned: talk.turned || !told.tool }
    case 'answered':
      return { ...talk, doing: undefined }
    case 'acted':
      return { ...talk, lines: add(talk, told) }
    case 'hushed':
      return { ...talk, doing: undefined, speaking: false }
    default:
      return talk
  }
}

/** The talk once he starts to say `text`: what follows what he was saying goes on in its line. */
export function say(talk: Talk, text: string): Talk {
  const last = talk.lines.at(-1)
  const lines =
    last && 'by' in last && last.by === 'wolf' && !talk.turned
      ? [...talk.lines.slice(0, -1), { ...last, text: `${last.text} ${text}` }]
      : add(talk, { by: 'wolf', text })
  return { ...talk, lines, turned: false, speaking: true }
}
