import { skyline } from '@/lib/analytics/city'
import { weekday } from '@/lib/analytics/format'
import { floor, footprint, iso, shade } from '@/lib/analytics/iso'
import type { Poster } from '@/lib/analytics/poster'
import { t } from '@/lib/i18n'
import { WOLF } from '@/lib/logo'
import { REPOSITORY } from '@/lib/repository'

// The shape a social network shows whole, at twice its size so that it stays sharp.
export const SIZE = { width: 1200, height: 675 }
const DENSITY = 2
const MARGIN = 56
const BAND = 68
const HOURS = 24
const HERO = { size: 128, least: 72, room: 470 }
const FACTS = { top: 404, column: 235, row: 68, columns: 2 }
const STAGE = { left: 500, right: SIZE.width - 32, top: 158, bottom: SIZE.height - BAND - 28 }

const DISPLAY = '"Alfa Slab One"'
const SANS = '"Inter Variable"'
const MONO = '"JetBrains Mono Variable"'
const FONTS = [`16px ${DISPLAY}`, `600 16px ${SANS}`, `500 16px ${MONO}`, `600 16px ${MONO}`]

type Role = 'background' | 'foreground' | 'muted-foreground' | 'primary' | 'primary-foreground' | 'blood' | 'destructive' | 'border'

interface Hand {
  pen: CanvasRenderingContext2D
  colour: (role: Role) => string
}

interface Lettering {
  font: string
  fill: string
  align?: CanvasTextAlign
  spacing?: number
}

/** Draws the poster on a canvas of the page: nothing of it reaches a server. */
export async function paint(canvas: HTMLCanvasElement, poster: Poster) {
  await Promise.all(FONTS.map((font) => document.fonts.load(font)))
  canvas.width = SIZE.width * DENSITY
  canvas.height = SIZE.height * DENSITY
  const pen = canvas.getContext('2d', { alpha: false })
  if (!pen) throw new Error('This browser draws no pictures.')
  pen.scale(DENSITY, DENSITY)
  const roles = getComputedStyle(document.documentElement)
  const hand: Hand = { pen, colour: (role) => roles.getPropertyValue(`--${role}`).trim() }
  ground(hand)
  town(hand, poster)
  heading(hand, poster)
  numbers(hand, poster)
  band(hand)
}

function write(pen: CanvasRenderingContext2D, text: string, x: number, y: number, { font, fill, align = 'left', spacing = 0 }: Lettering) {
  pen.font = font
  pen.fillStyle = fill
  pen.textAlign = align
  pen.letterSpacing = `${spacing}px`
  pen.fillText(text, x, y)
}

/** Heavy yellow letters over a hard red shadow, as the title of the film. */
function title({ pen, colour }: Hand, text: string, x: number, y: number, size: number) {
  const lettering = { font: `${size}px ${DISPLAY}`, spacing: size * 0.02 }
  const drop = size * 0.07
  write(pen, text, x + drop, y + drop, { ...lettering, fill: colour('blood') })
  write(pen, text, x, y, { ...lettering, fill: colour('primary') })
}

function polygon(pen: CanvasRenderingContext2D, points: string, fill: string) {
  pen.fillStyle = fill
  pen.fill(new Path2D(`M${points}Z`))
}

function ground({ pen, colour }: Hand) {
  pen.fillStyle = colour('background')
  pen.fillRect(0, 0, SIZE.width, SIZE.height)
}

/** The city, as large as its stage allows, standing on the middle of its floor. */
function town({ pen, colour }: Hand, { towers, days }: Poster) {
  const span = days.length
  const sky = skyline(towers.map(({ block }) => block))
  const room = footprint(span, HOURS)
  const scale = Math.min((STAGE.right - STAGE.left) / room.width, (STAGE.bottom - STAGE.top) / (room.height + sky.above))
  const left = (STAGE.left + STAGE.right - room.width * scale) / 2 + footprint(0, HOURS).width * scale
  const top = (STAGE.top + STAGE.bottom + (sky.above - room.height) * scale) / 2
  const projection = iso(scale, [left, top])
  const paper = (share: number) => `color-mix(in oklch, ${colour('foreground')} ${share}%, ${colour('background')})`
  polygon(pen, floor(projection, 0, 0, span, HOURS), paper(5))
  days.forEach((at, slot) => {
    if (weekday(new Date(at * 1000)) >= 5) polygon(pen, floor(projection, slot, 0, 1, HOURS), paper(9))
  })
  for (const { block, hue } of towers) {
    const faces = sky.faces(projection, block)
    polygon(pen, faces.left, shade(hue, 30))
    polygon(pen, faces.right, shade(hue, 55))
    polygon(pen, faces.top, hue)
  }
}

function heading(hand: Hand, { period, dates, models }: Poster) {
  const { pen, colour } = hand
  pen.save()
  pen.translate(MARGIN - 6, 40)
  pen.scale(2, 2)
  pen.fillStyle = colour('primary')
  pen.fill(new Path2D(WOLF.head))
  pen.fillStyle = colour('background')
  pen.fill(new Path2D(WOLF.face))
  pen.fillStyle = colour('blood')
  pen.fill(new Path2D(WOLF.tie))
  pen.restore()
  title(hand, 'MR. WOLF', MARGIN + 72, 88, 40)
  const right = SIZE.width - MARGIN
  write(pen, period.toUpperCase(), right, 68, { font: `600 18px ${MONO}`, fill: colour('foreground'), align: 'right', spacing: 3 })
  write(pen, dates, right, 94, { font: `500 15px ${MONO}`, fill: colour('muted-foreground'), align: 'right' })
  let x = right
  for (const { name, share, hue } of models.toReversed()) {
    for (const [said, role] of [[share, 'foreground'], [name, 'muted-foreground']] as const) {
      write(pen, said, x, 126, { font: `600 15px ${SANS}`, fill: colour(role), align: 'right' })
      x -= pen.measureText(said).width + 7
    }
    x -= 13
    pen.fillStyle = hue
    pen.fillRect(x, 114, 13, 13)
    x -= 20
  }
}

function numbers(hand: Hand, { tokens, cached, facts }: Poster) {
  const { pen, colour } = hand
  pen.font = `${HERO.size}px ${DISPLAY}`
  const size = Math.max(HERO.least, Math.min(HERO.size, (HERO.size * HERO.room) / pen.measureText(tokens).width))
  write(pen, t('analytics.tile.tokens').toUpperCase(), MARGIN, 172, { font: `600 18px ${MONO}`, fill: colour('destructive'), spacing: 6 })
  title(hand, tokens, MARGIN, 196 + size * 0.78, size)
  write(pen, cached, MARGIN, 236 + size * 0.78, { font: `500 17px ${SANS}`, fill: colour('muted-foreground') })
  facts.forEach(({ label, value }, index) => {
    const x = MARGIN + (index % FACTS.columns) * FACTS.column
    const y = FACTS.top + Math.floor(index / FACTS.columns) * FACTS.row
    write(pen, value, x, y, { font: `600 32px ${SANS}`, fill: colour('foreground') })
    write(pen, label, x, y + 22, { font: `500 14px ${SANS}`, fill: colour('muted-foreground') })
  })
}

/** Where to find Mr. Wolf, on a band of its yellow. */
function band({ pen, colour }: Hand) {
  const top = SIZE.height - BAND
  pen.fillStyle = colour('primary')
  pen.fillRect(0, top, SIZE.width, BAND)
  pen.fillStyle = colour('blood')
  pen.fillRect(0, top - 6, SIZE.width, 6)
  const middle = top + BAND / 2 + 7
  const fill = colour('primary-foreground')
  write(pen, REPOSITORY.replace('https://', ''), MARGIN, middle, { font: `600 21px ${MONO}`, fill })
  write(pen, t('analytics.poster.tagline'), SIZE.width - MARGIN, middle, { font: `600 17px ${SANS}`, fill, align: 'right' })
}
