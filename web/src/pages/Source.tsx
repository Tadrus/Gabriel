import { HugeiconsIcon } from '@hugeicons/react'
import { ArrowLeft01Icon, CheckmarkCircle02Icon } from '@hugeicons/core-free-icons'
import { Link, useParams } from '@tanstack/react-router'
import { GlassButton } from '@/components/liquid-glass'
import { EmptyState, Panel } from '@/components/ui'
import { useT } from '@/i18n'
import { SOURCE_BY_ID } from '@/lib/data'

export function SourcePage() {
  const { t, locale } = useT()
  const params = useParams({ strict: false }) as { sourceId?: string }
  const source = params.sourceId ? SOURCE_BY_ID[params.sourceId] : undefined

  if (!source) {
    return (
      <div className="h-full overflow-y-auto p-4 sm:p-6">
        <EmptyState
          title={t('common.error')}
          action={<GlassButton asChild size="lg"><Link to="/app/rujukan">{t('common.back')}</Link></GlassButton>}
        />
      </div>
    )
  }

  const translation = source.terjemahan[locale] ?? source.terjemahan.id

  return (
    <div className="scroll-thin h-full overflow-x-hidden overflow-y-auto">
      <div className="mx-auto w-full max-w-[860px] px-4 py-5 sm:px-6 sm:py-7">
        <GlassButton asChild size="md" icon={<HugeiconsIcon icon={ArrowLeft01Icon} />} iconPosition="start">
          <Link to="/app/rujukan">{t('common.back')}</Link>
        </GlassButton>

        <Panel className="mt-4 p-5 sm:p-7">
          <h2 className="h2">{source.kitab}</h2>
          <p className="text-muted mono mt-1 text-sm">{source.ref}</p>

          <dl className="mt-4 grid grid-cols-1 gap-x-8 gap-y-1.5 text-xs sm:grid-cols-2">
            {[
              [t('src.author'), source.author],
              [t('src.narrator'), source.narrator],
              [t('src.grade'), source.grade],
              [t('src.chapter'), source.chapter],
            ]
              .filter((row): row is [string, string] => Boolean(row[1]))
              .map(([label, value]) => (
                <div key={label} className="flex gap-3">
                  <dt className="text-muted w-16 shrink-0">{label}</dt>
                  <dd className="min-w-0">{value}</dd>
                </div>
              ))}
          </dl>

          <div className="panel-soft mt-6 p-4 sm:p-5" style={{ borderInlineStartWidth: 3, borderInlineStartColor: 'var(--gb-cite)' }}>
            <p className="arabic" lang="ar" dir="rtl">{source.arab}</p>
            <p className="mt-4 max-w-[68ch] text-[15px] leading-relaxed">{translation}</p>
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <span className="panel-plain inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px]">
                <HugeiconsIcon icon={CheckmarkCircle02Icon} className="size-3.5" />
                {t('chat.citation.verified')}
              </span>
            </div>
          </div>
        </Panel>
      </div>
    </div>
  )
}
