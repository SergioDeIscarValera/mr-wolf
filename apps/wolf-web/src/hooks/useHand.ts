import { type ClipboardEvent, type FormEvent, type KeyboardEvent, type PointerEvent, type RefObject, type WheelEvent, useEffect, useRef } from 'react'
import type { BrowserInput, Key, Pointer, Wheel } from '@/contracts.gen'

type Button = NonNullable<Pointer['button']>
type Edit = NonNullable<Key['commands']>[number]
interface Place {
  clientX: number
  clientY: number
  timeStamp: number
}

const BUTTONS: Button[] = ['left', 'middle', 'right']
const EDITS: Record<string, Edit> = { a: 'selectAll', c: 'copy', x: 'cut', y: 'redo' }
const MAC = /Mac|iP/.test(navigator.platform)
// How soon and how near the last one a press is one more of the same.
const AGAIN_MS = 400
const NEAR = 6
// How far a finger goes before it scrolls, and how long it stays before it holds what is under it.
const SCROLLS = 8
const HOLDS_MS = 450
// A line and a notch of a wheel that counts in lines, in pixels.
const LINE = 40
// What the field holds when nothing is being written in it: a keyboard with no keys only says
// what it erased, so there is always something to erase.
const FILLER = '_'.repeat(32)

/** Alt 1, Control 2, Meta 4, Shift 8, added up, as the browser on the other side counts them. */
const modifiers = (event: { altKey: boolean; ctrlKey: boolean; metaKey: boolean; shiftKey: boolean }) =>
  (event.altKey ? 1 : 0) + (event.ctrlKey ? 2 : 0) + (event.metaKey ? 4 : 0) + (event.shiftKey ? 8 : 0)

/** The button held while the pointer moves. */
const held = (buttons: number): Button => (buttons & 1 ? 'left' : buttons & 2 ? 'right' : buttons & 4 ? 'middle' : 'none')

/** What a shortcut edits on the page, with Command on a Mac as with Control elsewhere. */
function edits(event: KeyboardEvent): Edit[] {
  if (!(event.ctrlKey || event.metaKey) || event.altKey) return []
  const key = event.key.toLowerCase()
  if (key === 'z') return [event.shiftKey ? 'redo' : 'undo']
  return key in EDITS ? [EDITS[key]] : []
}

/** Whether a key writes a character. AltGr writes, and so does Option on a Mac: @ and € are there. */
function writes(event: KeyboardEvent) {
  if (event.key.length !== 1 || event.metaKey) return false
  return event.getModifierState('AltGraph') || (!event.ctrlKey && (!event.altKey || MAC))
}

/**
 * The hand of the person on the page that `board` shows: what they do on it, sent as done on the
 * page while `on`. Moves and the wheel go once a frame, which is as many as a page can use. The
 * keys are taken by `field`, a real one out of sight, so accents, other alphabets and the
 * keyboard of a phone write as they do anywhere.
 */
export function useHand(on: boolean, send: (input: BrowserInput) => void, board: RefObject<HTMLCanvasElement | null>) {
  const field = useRef<HTMLTextAreaElement>(null)
  const waiting = useRef<{ move?: Pointer; wheel?: Wheel; frame: number }>({ frame: 0 })
  const last = useRef({ at: 0, x: 0, y: 0, button: '', clicks: 0 })
  const finger = useRef<{ id: number; x: number; y: number; does: 'nothing' | 'scrolls' | 'holds'; holds?: ReturnType<typeof setTimeout> }>(undefined)
  // Whether a press of the pointer was sent and not let go of yet.
  const pressed = useRef(false)
  // The keys held on the page, by what lets go of each.
  const holding = useRef(new Map<string, Key>())
  const written = useRef(FILLER)
  useEffect(() => {
    const asked = waiting.current
    return () => {
      cancelAnimationFrame(asked.frame)
      clearTimeout(finger.current?.holds)
    }
  }, [])

  const flush = () => {
    const { move, wheel, frame } = waiting.current
    cancelAnimationFrame(frame)
    waiting.current = { frame: 0 }
    if (move) send(move)
    if (wheel) send(wheel)
  }
  const soon = (what: { move?: Pointer; wheel?: Wheel }) => {
    waiting.current = { ...waiting.current, ...what }
    waiting.current.frame ||= requestAnimationFrame(flush)
  }
  /** Sends it now, after what waits for the next frame: the page is told in the order it was done. */
  const now = (input: BrowserInput) => {
    flush()
    send(input)
  }

  /** Where on the page the pointer is, from 0 to 1 across its picture. */
  const place = ({ clientX, clientY }: Place) => {
    const box = board.current!.getBoundingClientRect()
    const within = (value: number) => Math.min(1, Math.max(0, value))
    return { x: within((clientX - box.left) / box.width), y: within((clientY - box.top) / box.height) }
  }
  const press = (at: Place, button: Button, held = 0) => {
    const { at: when, x, y, button: before, clicks } = last.current
    const near = Math.hypot(at.clientX - x, at.clientY - y) < NEAR
    const again = button === before && near && at.timeStamp - when < AGAIN_MS
    last.current = { at: at.timeStamp, x: at.clientX, y: at.clientY, button, clicks: again ? clicks + 1 : 1 }
    pressed.current = true
    now({ type: 'pointer', kind: 'down', ...place(at), button, clicks: last.current.clicks, modifiers: held })
  }
  /** Also once the hand was taken away: the page would go on holding it. */
  const release = (at: Place, button: Button, held = 0) => {
    if (!pressed.current) return
    pressed.current = false
    now({ type: 'pointer', kind: 'up', ...place(at), button, clicks: last.current.clicks, modifiers: held })
  }
  const scroll = (at: Place, dx: number, dy: number) => {
    const { dx: x = 0, dy: y = 0 } = waiting.current.wheel ?? {}
    soon({ wheel: { type: 'wheel', ...place(at), dx: x + dx, dy: y + dy } })
  }
  const stroke = (key: string, key_code: number, text = '') => {
    now({ type: 'key', kind: 'down', key, code: key, key_code, text })
    now({ type: 'key', kind: 'up', key, code: key, key_code })
  }

  /** What was written in the field since it was last looked at, done on the page: what is gone is erased. */
  const write = () => {
    if (!field.current) return
    const [was, is] = [written.current, field.current.value]
    let same = 0
    while (same < Math.min(was.length, is.length) && was[same] === is[same]) same++
    for (let gone = was.length; gone > same; gone--) stroke('Backspace', 8)
    is.slice(same).split('\n').forEach((line, at) => {
      if (at > 0) stroke('Enter', 13, '\r')
      if (line) now({ type: 'text', text: line })
    })
    written.current = is
  }
  const clear = () => {
    if (!field.current) return
    field.current.value = written.current = FILLER
    field.current.setSelectionRange(FILLER.length, FILLER.length)
  }
  const focus = () => {
    clear()
    field.current?.focus({ preventScroll: true })
  }

  const key = (kind: 'down' | 'up') => (event: KeyboardEvent) => {
    // What is being composed, an accent for one, is sent once it is written.
    if (!on || event.nativeEvent.isComposing || event.keyCode === 229 || event.key === 'Dead') return
    // One pressed somewhere else, as the Enter that sent an address, is not the page's to hear of.
    if (kind === 'up' && !holding.current.delete(event.code || event.key)) return
    // Pasting is the browser's own gesture here: its text is sent whole by `onPaste`.
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'v') return
    event.preventDefault()
    const text = event.key === 'Enter' ? '\r' : writes(event) ? event.key : ''
    const commands = kind === 'down' && !text ? edits(event) : []
    const same = { type: 'key', key: event.key, code: event.code, key_code: event.keyCode } as const
    if (kind === 'down') holding.current.set(event.code || event.key, { ...same, kind: 'up' })
    now({
      ...same,
      kind,
      text: kind === 'down' ? text : '',
      // Those that made the character are not held for anything else.
      modifiers: writes(event) ? modifiers(event) & 8 : modifiers(event),
      ...(commands.length > 0 && { commands }),
    })
  }
  const touched = (event: PointerEvent<HTMLCanvasElement>) => {
    if (finger.current) return
    const at = { clientX: event.clientX, clientY: event.clientY, timeStamp: event.timeStamp }
    const does = { id: event.pointerId, x: at.clientX, y: at.clientY, does: 'nothing' as const }
    const holds = setTimeout(() => {
      finger.current = { ...does, does: 'holds' }
      press(at, 'left')
    }, HOLDS_MS)
    finger.current = { ...does, holds }
  }
  const lifted = (event: PointerEvent<HTMLCanvasElement>, tapped: boolean) => {
    const was = finger.current
    if (was?.id !== event.pointerId) return
    clearTimeout(was.holds)
    finger.current = undefined
    if (was.does === 'scrolls' || (was.does === 'nothing' && !tapped)) return flush()
    if (was.does === 'nothing') {
      now({ type: 'pointer', kind: 'move', ...place(event) })
      press(event, 'left')
    }
    release(event, 'left')
  }

  return {
    field,
    focus,
    page: {
      onPointerDown: (event: PointerEvent<HTMLCanvasElement>) => {
        if (!on) return
        event.preventDefault()
        // Under the finger or the pointer: a phone brings into sight the field that has the keys.
        if (field.current) {
          const box = field.current.parentElement!.getBoundingClientRect()
          field.current.style.translate = `${event.clientX - box.left}px ${event.clientY - box.top}px`
          focus()
        }
        // It stays the hand's until it lets go, over the picture or not.
        event.currentTarget.setPointerCapture?.(event.pointerId)
        if (event.pointerType === 'touch') touched(event)
        else press(event, BUTTONS[event.button] ?? 'left', modifiers(event))
      },
      onPointerUp: (event: PointerEvent<HTMLCanvasElement>) => {
        if (event.pointerType === 'touch') lifted(event, true)
        else release(event, BUTTONS[event.button] ?? 'left', modifiers(event))
      },
      onPointerCancel: (event: PointerEvent<HTMLCanvasElement>) => {
        if (event.pointerType === 'touch') lifted(event, false)
        else release(event, 'left')
      },
      onPointerMove: (event: PointerEvent<HTMLCanvasElement>) => {
        if (!on) return
        const move = finger.current
        if (event.pointerType !== 'touch' || move?.does === 'holds') {
          const button = move ? 'left' : held(event.buttons)
          soon({ move: { type: 'pointer', kind: 'move', ...place(event), button, modifiers: modifiers(event) } })
          return
        }
        if (move?.id !== event.pointerId) return
        const [dx, dy] = [move.x - event.clientX, move.y - event.clientY]
        if (move.does === 'nothing' && Math.hypot(dx, dy) < SCROLLS) return
        clearTimeout(move.holds)
        finger.current = { id: move.id, x: event.clientX, y: event.clientY, does: 'scrolls' }
        // The page goes with the finger, however small its picture is.
        const drawn = event.currentTarget.width / event.currentTarget.getBoundingClientRect().width
        scroll(event, dx * drawn, dy * drawn)
      },
      onWheel: (event: WheelEvent<HTMLCanvasElement>) => {
        const unit = event.deltaMode === 1 ? LINE : event.deltaMode === 2 ? event.currentTarget.clientHeight : 1
        if (on) scroll(event, event.deltaX * unit, event.deltaY * unit)
      },
    },
    keys: {
      onKeyDown: key('down'),
      onKeyUp: key('up'),
      // Whoever goes elsewhere with a key down lets go of it there.
      onBlur: () => {
        holding.current.forEach((lets) => now(lets))
        holding.current.clear()
      },
      onPaste: (event: ClipboardEvent) => {
        if (!on) return
        event.preventDefault()
        now({ type: 'text', text: event.clipboardData.getData('text') })
      },
      onInput: (event: FormEvent<HTMLTextAreaElement>) => {
        const composing = (event.nativeEvent as InputEvent).isComposing
        // The keyboard of a phone composes whole words: they are seen as they are written.
        if (!on || (composing && matchMedia('(pointer: fine)').matches)) return
        write()
        if (!composing) clear()
      },
      onCompositionEnd: () => {
        if (on) write()
        clear()
      },
    },
    /** Copies what is selected on the page, as Control C does. */
    copy: () => {
      const key = { type: 'key', key: 'c', code: 'KeyC', key_code: 67, modifiers: 2 } as const
      now({ ...key, kind: 'down', commands: ['copy'] })
      now({ ...key, kind: 'up' })
    },
  }
}
