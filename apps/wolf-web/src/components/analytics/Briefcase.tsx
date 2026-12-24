import { memo } from 'react'
import type { Analytics } from '@/contracts.gen'
import { Chart, Readout } from '@/components/analytics/Hover'
import { Empty, Panel } from '@/components/analytics/Panel'
import { useHover } from '@/hooks/useHover'
import { useWidth } from '@/hooks/useWidth'
import { percent, whole } from '@/lib/analytics/format'
import { squarify } from '@/lib/analytics/geometry'
import { backToFront, iso, prism, shade } from '@/lib/analytics/iso'
import { hueOf } from '@/lib/analytics/palette'
import { ranked, totalBy } from '@/lib/analytics/slice'
import { t } from '@/lib/i18n'

const WIDE = 11
const DEEP = 9
const LOW = 0.3
const TALL = 2.4
const INSET = 0.06
const PAD = 14
const COS = Math.cos(Math.PI / 6)
const SIN = Math.sin(Math.PI / 6)

interface Kind {
  extension: string
  written: number
  edited: number
}

/**
 * What is inside: every file an agent wrote or edited, by its kind, as blocks on a floor whose
 * area is how often. A block stands tall when most of its files were written whole, and low when
 * they were edited in place.
 */
export const Briefcase = memo(function Briefcase({ data, extensions }: { data: Analytics; extensions: Map<string, string> }) {
  const [ref, width] = useWidth<HTMLDivElement>()
  const { held, drawing } = useHover()
  const written = totalBy(data.files, ({ extension }) => extension, ({ written }) => written)
  const edited = totalBy(data.files, ({ extension }) => extension, ({ edited }) => edited)
  const touched = totalBy(data.files, ({ extension }) => extension, ({ written, edited }) => written + edited)
  const kinds: Kind[] = ranked(touched).map((extension) => ({ extension, written: written.get(extension) ?? 0, edited: edited.get(extension) ?? 0 }))
  const total = kinds.reduce((sum, { written, edited }) => sum + written + edited, 0)
  const blocks = backToFront(
    squarify(kinds, ({ written, edited }) => written + edited, { x: 0, y: 0, width: WIDE, height: DEEP }).map(({ item, x, y, width, height }) => ({ item, x, y, width, depth: height })),
  )
  const rise = ({ written, edited }: Kind) => LOW + (TALL * written) / Math.max(1, written + edited)
  const scale = Math.max(1, Math.min((width - 2 * PAD) / ((WIDE + DEEP) * COS), 40))
  const above = (LOW + TALL) * scale + PAD
  const projection = iso(scale, [(width - (WIDE + DEEP) * COS * scale) / 2 + DEEP * COS * scale, above])
  const height = above + (WIDE + DEEP) * SIN * scale + PAD
  const named = (extension: string) => (extension ? `.${extension}` : t('analytics.noextension'))
  const table = {
    head: [t('analytics.extension'), t('analytics.written'), t('analytics.edited')],
    rows: kinds.map(({ extension, written, edited }) => [named(extension), written, edited]),
  }
  const lit = held && kinds.find(({ extension }) => extension === held.mark)
  return (
    <Panel chapter={8} title={t('analytics.briefcase')} table={table}>
      <div ref={ref}>
        {total === 0 ? (
          <Empty />
        ) : (
          <Chart>
            <svg role="img" aria-label={t('analytics.briefcase')} width={width} height={height} className="block" {...drawing}>
              {blocks.map(({ item, x, y, width: wide, depth }) => {
                const hue = hueOf(extensions, item.extension)
                const tall = rise(item)
                const faces = prism(projection, x + INSET, y + INSET, Math.max(0, wide - 2 * INSET), Math.max(0, depth - 2 * INSET), 0, tall)
                const [labelX, labelY] = projection.at(x + wide / 2, y + depth / 2, tall)
                const roomy = Math.min(wide, depth) * scale > 34
                return (
                  <g key={item.extension} data-mark={item.extension} opacity={lit && lit !== item ? 0.4 : 1} className="rise-up transition-opacity duration-200">
                    <polygon points={faces.left} style={{ fill: shade(hue, 35) }} />
                    <polygon points={faces.right} style={{ fill: shade(hue, 58) }} />
                    <polygon points={faces.top} style={{ fill: hue }} />
                    {roomy && (
                      <text x={labelX} y={labelY + 4} textAnchor="middle" className="pointer-events-none fill-foreground font-mono text-[0.6875rem] font-semibold" style={{ paintOrder: 'stroke', stroke: 'var(--card)', strokeWidth: 3 }}>
                        {named(item.extension)}
                      </text>
                    )}
                  </g>
                )
              })}
            </svg>
            <p className="mt-1 text-center text-[0.6875rem] text-muted-foreground">{t('analytics.briefcase.key')}</p>
            {lit && held && (
              <Readout
                at={held}
                width={width}
                title={named(lit.extension)}
                lines={[
                  { value: whole(lit.written), label: t('analytics.written'), colour: hueOf(extensions, lit.extension) },
                  { value: whole(lit.edited), label: t('analytics.edited') },
                  { value: percent((lit.written + lit.edited) / total), label: t('analytics.share') },
                ]}
              />
            )}
          </Chart>
        )}
      </div>
    </Panel>
  )
})
