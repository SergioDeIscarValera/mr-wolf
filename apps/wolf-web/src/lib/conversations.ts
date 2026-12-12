import type { Transcript } from '@/lib/transcript'

/** The conversations read last, by session: one opened again shows at once, and asks only for what came since. */
export class Conversations {
  private readonly read = new Map<string, Transcript>()
  private readonly size: number

  constructor(size: number) {
    this.size = size
  }

  get(session: string): Transcript | undefined {
    return this.read.get(session)
  }

  keep(session: string, transcript: Transcript) {
    this.read.delete(session)
    this.read.set(session, transcript)
    for (const oldest of this.read.keys()) {
      if (this.read.size <= this.size) break
      this.read.delete(oldest)
    }
  }

  forget(session: string) {
    this.read.delete(session)
  }
}
