import { type ComponentProps, memo, type ReactElement, useRef, useState } from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Icon } from '@/components/Icon'
import { copy } from '@/lib/clipboard'
import { t } from '@/lib/i18n'

const COPIED_MS = 2000

/** A block of code, and the way to take it whole: in sight under a hand on it, or a finger. */
function Code(props: ComponentProps<'pre'>) {
  const code = useRef<HTMLPreElement>(null)
  const [copied, setCopied] = useState(false)
  const take = async () => {
    setCopied(await copy((code.current?.textContent ?? '').replace(/\n$/, '')))
    setTimeout(() => setCopied(false), COPIED_MS)
  }
  const label = t(copied ? 'command.copied' : 'command.copy')
  return (
    <div className="group/code relative">
      <pre
        ref={code}
        className="overflow-x-auto rounded-md bg-muted p-3 text-xs pointer-coarse:pr-12 [&>code]:bg-transparent [&>code]:p-0"
        {...props}
      />
      <button
        aria-label={label}
        title={label}
        data-copied={copied || undefined}
        className="absolute top-1.5 right-1.5 grid size-7 place-items-center rounded-md bg-muted text-muted-foreground opacity-0 outline-none group-hover/code:opacity-100 hover:text-foreground focus-visible:opacity-100 focus-visible:ring-2 focus-visible:ring-ring data-copied:text-primary data-copied:opacity-100 pointer-coarse:top-0.5 pointer-coarse:right-0.5 pointer-coarse:size-9 pointer-coarse:opacity-100"
        onClick={() => void take()}
      >
        <Icon name={copied ? 'check' : 'content_copy'} className="text-[1rem]!" />
      </button>
    </div>
  )
}

// Agents answer in Markdown. Each element gets its look here, once.
const components: Components = {
  p: (props) => <p className="leading-relaxed" {...props} />,
  a: (props) => <a className="text-primary underline underline-offset-4" target="_blank" rel="noreferrer" {...props} />,
  ul: (props) => <ul className="list-disc space-y-1 pl-5" {...props} />,
  ol: (props) => <ol className="list-decimal space-y-1 pl-5" {...props} />,
  h1: (props) => <h3 className="text-base font-semibold" {...props} />,
  h2: (props) => <h3 className="text-base font-semibold" {...props} />,
  h3: (props) => <h3 className="font-semibold" {...props} />,
  code: (props) => <code className="rounded bg-muted px-1 py-0.5 font-mono text-[0.85em]" {...props} />,
  pre: Code,
  blockquote: (props) => <blockquote className="border-l-2 pl-3 text-muted-foreground" {...props} />,
  // Wider than the chat, a table moves under the finger: the chat around it stays put.
  table: (props) => (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left text-xs" {...props} />
    </div>
  ),
  th: (props) => <th className="border-b px-2 py-1 font-medium" {...props} />,
  td: (props) => <td className="border-b px-2 py-1" {...props} />,
}

const plugins = [remarkGfm]
const drawn = new WeakMap<object, ReactElement>()

/**
 * Parsing is the costly part of a transcript: each text is parsed once, and its drawing kept as
 * long as what holds it, so a conversation opened again is not parsed again.
 */
export const Markdown = memo(function Markdown({ of }: { of: { text: string } }) {
  let element = drawn.get(of)
  if (!element) drawn.set(of, (element = ReactMarkdown({ children: of.text, remarkPlugins: plugins, components })))
  return <div className="space-y-3 break-words">{element}</div>
})
