import { skyline } from '@/lib/analytics/city'
import { weekday } from '@/lib/analytics/format'
import { floor, footprint, iso, shade } from '@/lib/analytics/iso'
import type { Layout } from '@/lib/analytics/layout'
import type { Poster } from '@/lib/analytics/poster'
import { t } from '@/lib/i18n'
import { WOLF } from '@/lib/logo'
import { REPOSITORY } from '@/lib/repository'

// Twice the size of the layout, so that it stays sharp.
const DENSITY = 2
const HOURS = 24
const LEAST_HERO = 72
const LEGEND = { line: 126, box: 13, inside: 7, apart: 20 }

const DISPLAY = '"Alfa Slab One"'
const SANS = '"Inter Variable"'
const MONO = '"JetBrains Mono Variable"'
const FONTS = [`16px ${DISPLAY}`, `600 16px ${SANS}`, `500 16px ${MONO}`, `600 16px ${MONO}`]

type Role = 'background' | 'foreground' | 'muted-foreground' | 'primary' | 'primary-foreground' | 'blood' | 'destructive' | 'border'

interface Hand {
  pen: CanvasRenderingContext2D
  colour: (role: Role) => string
  layout: Layout
}

interface Lettering {
  font: string
  fill: string
  align?: CanvasTextAlign
  spacing?: number
}

/** Draws the poster on a canvas of the page: nothing of it reaches a server. */
export async function paint(canvas: HTMLCanvasElement, poster: Poster, layout: Layout) {
  await Promise.all(FONTS.map((font) => document.fonts.load(font)))
  canvas.width = layout.width * DENSITY
  canvas.height = layout.height * DENSITY
  const pen = canvas.getContext('2d', { alpha: false })
  if (!pen) throw new Error('This browser draws no pictures.')
  pen.scale(DENSITY, DENSITY)
  const roles = getComputedStyle(document.documentElement)
  const hand: Hand = { pen, colour: (role) => roles.getPropertyValue(`--${role}`).trim(), layout }
  ground(hand)
  town(hand, poster)
  heading(hand, poster)
  legend(hand, poster)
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

function ground({ pen, colour, layout }: Hand) {
  pen.fillStyle = colour('background')
  pen.fillRect(0, 0, layout.width, layout.height)
}

/** The city, as large as its stage allows, standing on the middle of its floor. */
function town({ pen, colour, layout: { stage } }: Hand, { towers, days }: Poster) {
  const span = days.length
  const sky = skyline(towers.map(({ block }) => block))
  const room = footprint(span, HOURS)
  const scale = Math.min((stage.right - stage.left) / room.width, (stage.bottom - stage.top) / (room.height + sky.above))
  const left = (stage.left + stage.right - room.width * scale) / 2 + footprint(0, HOURS).width * scale
  const top = (stage.top + stage.bottom + (sky.above - room.height) * scale) / 2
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

function heading(hand: Hand, { period, dates }: Poster) {
  const { pen, colour, layout } = hand
  pen.save()
  pen.translate(layout.margin - 6, 40)
  pen.scale(2, 2)
  pen.fillStyle = colour('primary')
  pen.fill(new Path2D(WOLF.head))
  pen.fillStyle = colour('background')
  pen.fill(new Path2D(WOLF.face))
  pen.fillStyle = colour('blood')
  pen.fill(new Path2D(WOLF.tie))
  pen.restore()
  title(hand, 'MR. WOLF', layout.margin + 72, 88, 40)
  const right = layout.width - layout.margin
  write(pen, period.toUpperCase(), right, 68, { font: `600 18px ${MONO}`, fill: colour('foreground'), align: 'right', spacing: 3 })
  write(pen, dates, right, 94, { font: `500 15px ${MONO}`, fill: colour('muted-foreground'), align: 'right' })
}

/** The models against the right edge, as many of the first as the width has room for. */
function legend({ pen, colour, layout }: Hand, { models }: Poster) {
  const font = `600 15px ${SANS}`
  const { line, box, inside, apart } = LEGEND
  pen.font = font
  pen.letterSpacing = '0px'
  const wide = (text: string) => pen.measureText(text).width
  const keys = models.map((model) => ({ ...model, width: box + inside + wide(model.name) + inside + wide(model.share) + apart }))
  const total = () => keys.reduce((sum, { width }) => sum + width, -apart)
  while (total() > layout.width - 2 * layout.margin) keys.pop()
  let x = layout.width - layout.margin - total()
  for (const { name, share, hue, width } of keys) {
    pen.fillStyle = hue
    pen.fillRect(x, line - box + 1, box, box)
    write(pen, name, x + box + inside, line, { font, fill: colour('muted-foreground') })
    write(pen, share, x + width - apart, line, { font, fill: colour('foreground'), align: 'right' })
    x += width
  }
}

function numbers(hand: Hand, { tokens, cached, facts }: Poster) {
  const { pen, colour, layout } = hand
  const { margin, hero, facts: grid } = layout
  pen.font = `${hero.size}px ${DISPLAY}`
  const size = Math.max(LEAST_HERO, Math.min(hero.size, (hero.size * hero.room) / pen.measureText(tokens).width))
  const line = hero.top + 24 + size * 0.78
  write(pen, t('analytics.tile.tokens').toUpperCase(), margin, hero.top, { font: `600 18px ${MONO}`, fill: colour('destructive'), spacing: 6 })
  title(hand, tokens, margin, line, size)
  write(pen, cached, margin, line + 40, { font: `500 17px ${SANS}`, fill: colour('muted-foreground') })
  facts.forEach(({ label, value }, index) => {
    const x = margin + (index % grid.columns) * grid.column
    const y = grid.top + Math.floor(index / grid.columns) * grid.row
    write(pen, value, x, y, { font: `600 32px ${SANS}`, fill: colour('foreground') })
    write(pen, label, x, y + 22, { font: `500 14px ${SANS}`, fill: colour('muted-foreground') })
  })
}

/** Where to find Mr. Wolf, on a band of its yellow. */
function band({ pen, colour, layout: { width, height, margin, band } }: Hand) {
  const { address, tagline } = band
  const top = height - band.height
  pen.fillStyle = colour('primary')
  pen.fillRect(0, top, width, band.height)
  pen.fillStyle = colour('blood')
  pen.fillRect(0, top - 6, width, 6)
  const fill = colour('primary-foreground')
  write(pen, REPOSITORY.replace('https://', ''), margin, top + address, { font: `600 21px ${MONO}`, fill })
  write(pen, t('analytics.poster.tagline'), tagline.align === 'left' ? margin : width - margin, top + tagline.line, { font: `600 17px ${SANS}`, fill, align: tagline.align })
}
