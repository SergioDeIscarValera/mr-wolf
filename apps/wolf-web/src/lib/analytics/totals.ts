import type { Analytics } from '@/contracts.gen'
import { tokenSum } from '@/lib/analytics/slice'

const sum = <T>(rows: T[], value: (row: T) => number) => rows.reduce((total, row) => total + value(row), 0)

/** The headline numbers of a slice. Commits and lines are those of Mr. Wolf alone. */
export function totals({ tokens, turns, sessions, commits, pulls, files }: Analytics) {
  const wolf = commits.filter(({ wolf }) => wolf)
  const urls = new Set(pulls.map(({ url }) => url))
  return {
    tokens: sum(tokens, ({ tokens }) => tokenSum(tokens)),
    cached: sum(tokens, ({ tokens }) => tokens.cache_read),
    turns: turns.length,
    completed: turns.filter(({ outcome }) => outcome === 'completed').length,
    seconds: sum(turns, ({ seconds }) => seconds),
    sessions: sessions.length,
    commits: sum(wolf, ({ commits }) => commits),
    added: sum(wolf, ({ added }) => added),
    removed: sum(wolf, ({ removed }) => removed),
    pulls: urls.size,
    repositories: new Set([...urls].map((url) => url.split('/pull/')[0])).size,
    files: sum(files, ({ written, edited }) => written + edited),
    extensions: new Set(files.map(({ extension }) => extension)).size,
  }
}
