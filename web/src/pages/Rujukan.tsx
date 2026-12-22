import { HugeiconsIcon } from '@hugeicons/react'
import { Alert01Icon, Search01Icon } from '@hugeicons/core-free-icons'
import { Link, useNavigate, useSearch } from '@tanstack/react-router'
import { useEffect, useRef, useState } from 'react'
import { GlassButton } from '@/components/liquid-glass'
import { GlassInput } from '@/components/liquid-glass/glass-input'
import { Panel } from '@/components/ui'
import { useT } from '@/i18n'
import { useApp } from '@/lib/app-context'
import { RUJUKAN_RESULTS, RUJUKAN_SUMMARY, SOURCE_BY_ID, type SearchResult } from '@/lib/data'

type SearchState =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'done'; results: SearchResult[]; summary: string | null; summaryUnavailable: 'quota' | 'error' | null; reranked: boolean }
  | { status: 'error' }
  | { status: 'blocked'; reset: string }

export function RujukanPage() {
  const { t, n, resetTime, locale } = useT()
  const { consumeQuota, quota, isGuest } = useApp()
  const navigate = useNavigate()
  const search = useSearch({ strict: false }) as { q?: string }
  const urlQuery = typeof search.q === 'string' ? search.q : ''
  const [query, setQuery] = useState(urlQuery)
  const [state, setState] = useState<SearchState>({ status: 'idle' })
  const lastRun = useRef('')

  const run = async (raw: string) => {
    const value = raw.trim()
    if (!value) return
    setState({ status: 'loading' })
    if (value.toLowerCase().includes('error')) {
      await new Promise((r) => setTimeout(r, 500))
      setState({ status: 'error' })
      return
    }
    const costUsd = 0.0006
    const before = quota
    const error = consumeQuota(costUsd)
    if (error) {
      setState({ status: 'blocked', reset: error.reset_at })
      return
    }
    await new Promise((r) => setTimeout(r, 650))
    const lower = value.toLowerCase()
    const empty = lower.includes('kosong') || lower.includes('tidak ada hasil')
    const reranked = !lower.includes('fallback')
    const results = empty ? [] : RUJUKAN_RESULTS.map((r, index) => ({ ...r, rank: index + 1 }))
    // The summary needs headroom in both windows after the search cost.
    const weeklyLeft = before.weekly.limit_usd * (before.weekly.remaining_pct / 100) - costUsd
    const dailyLeft = before.weekly.limit_usd * 0.5 * (before.daily.remaining_pct / 100) - costUsd
    const summaryUnavailable = !empty && Math.min(weeklyLeft, dailyLeft) < 0.0009 ? 'quota' : null
    setState({
      status: 'done',
      results,
      summary: empty || summaryUnavailable ? null : RUJUKAN_SUMMARY,
      summaryUnavailable,
      reranked,
    })
  }

  useEffect(() => {
    if (!urlQuery || urlQuery === lastRun.current) return
    lastRun.current = urlQuery
    setQuery(urlQuery)
    void run(urlQuery)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [urlQuery])

  const submit = (event?: React.FormEvent) => {
    event?.preventDefault()
    const value = query.trim()
    if (!value) return
    lastRun.current = value
    navigate({ to: '/app/rujukan', search: { q: value } })
    void run(value)
  }

  const runExample = (value: string) => {
    setQuery(value)
    lastRun.current = value
    navigate({ to: '/app/rujukan', search: { q: value } })
    void run(value)
  }

  return (
    <div className="scroll-thin h-full overflow-x-hidden overflow-y-auto">
      <div className="mx-auto w-full max-w-[920px] px-4 py-5 sm:px-6 sm:py-7">
        {isGuest ? (
          <div className="panel-soft mb-5 flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2.5">
            <p className="min-w-0 flex-1 text-xs leading-relaxed">{t('anon.banner')}</p>
            <Link to="/login" search={{ next: '/app/rujukan' }} className="link-underline inline-flex min-h-11 shrink-0 items-center text-sm font-medium">
              {t('anon.banner.cta')}
            </Link>
          </div>
        ) : null}

        <p className="text-muted max-w-[68ch] text-sm leading-relaxed">{t('ruj.sub')}</p>

        <form className="mt-5 flex flex-col gap-2 sm:flex-row sm:items-center" onSubmit={submit} role="search">
          <div className="min-w-0 flex-1">
            <GlassInput
              size="lg"
              value={query}
              onValueChange={(value) => setQuery(String(value))}
              placeholder={t('ruj.placeholder')}
              aria-label={t('ruj.placeholder')}
              clearLabel={t('common.close')}
              start={<HugeiconsIcon icon={Search01Icon} />}
              className="w-full"
            />
          </div>
          <GlassButton type="submit" size="lg" material="tinted" className="btn-primary-tint shrink-0" icon={<HugeiconsIcon icon={Search01Icon} />} iconPosition="start">
            {t('ruj.search')}
          </GlassButton>
        </form>

        <div className="mt-6" aria-live="polite">
          {state.status === 'loading' ? (
            <div className="flex flex-col gap-3" aria-label={t('common.loading')}>
              {[0, 1, 2].map((i) => (
                <div key={i} className="panel p-4">
                  <div className="skeleton h-3 w-28" />
                  <div className="skeleton mt-3 h-5 w-2/3" />
                  <div className="skeleton mt-3 h-4 w-full" />
                  <div className="skeleton mt-2 h-4 w-5/6" />
                </div>
              ))}
            </div>
          ) : null}

          {state.status === 'error' ? (
            <Panel className="flex flex-col items-center gap-3 px-4 py-8 text-center" role="alert">
              <HugeiconsIcon icon={Alert01Icon} className="size-6" />
              <p className="text-sm">{t('common.error')}</p>
              <GlassButton size="md" onClick={() => void run(query)}>{t('common.retry')}</GlassButton>
            </Panel>
          ) : null}

          {state.status === 'blocked' ? (
            <Panel className="flex items-start gap-3 px-4 py-4" role="alert">
              <HugeiconsIcon icon={Alert01Icon} className="mt-0.5 size-5 shrink-0" />
              <div>
                <p className="text-sm leading-relaxed">{t('ruj.quota.blocked', { time: resetTime(state.reset) })}</p>
                {isGuest ? <p className="text-muted mt-1 text-xs">{t('anon.banner')}</p> : null}
              </div>
            </Panel>
          ) : null}

          {state.status === 'done' ? (
            <>
              {state.summary ? (
                <Panel className="p-4 sm:p-5">
                  <p className="eyebrow mb-2">{t('ruj.summary.title')}</p>
                  <p className="max-w-[72ch] text-[15px] leading-relaxed">{state.summary}</p>
                </Panel>
              ) : null}
              {state.summaryUnavailable === 'quota' ? (
                <div className="panel-soft mt-3 flex items-start gap-2.5 px-3.5 py-3">
                  <HugeiconsIcon icon={Alert01Icon} className="mt-0.5 size-4 shrink-0" />
                  <p className="text-muted text-sm">{t('ruj.summary.quota')}</p>
                </div>
              ) : null}
              {state.summaryUnavailable === 'error' ? (
                <div className="panel-soft mt-3 flex items-start gap-2.5 px-3.5 py-3">
                  <HugeiconsIcon icon={Alert01Icon} className="mt-0.5 size-4 shrink-0" />
                  <p className="text-muted text-sm">{t('ruj.summary.error')}</p>
                </div>
              ) : null}

              <div className="mt-6 flex flex-wrap items-baseline justify-between gap-2">
                <h2 className="h3">{t('ruj.results.count', { n: n(state.results.length) })}</h2>
                {!state.reranked && state.results.length > 0 ? <p className="text-muted text-xs">{t('ruj.fallback')}</p> : null}
              </div>

              {state.results.length === 0 ? (
                <p className="text-muted mt-3 text-sm">{t('ruj.results.none')}</p>
              ) : (
                <div className="panel mt-3 overflow-hidden">
                  {state.results.map((result, index) => {
                    const source = SOURCE_BY_ID[result.source_id]
                    const translation = source.terjemahan[locale] ?? source.terjemahan.id
                    return (
                      <article
                        key={result.source_id}
                        className="grid grid-cols-[1.5rem_1fr] gap-x-2 p-4 sm:grid-cols-[2rem_1fr] sm:gap-x-3 sm:p-5"
                        style={index > 0 ? { borderTop: '1px solid var(--gb-border)' } : undefined}
                      >
                        <span className="mono text-muted tnum pt-0.5 text-xs" aria-hidden>{n(result.rank)}</span>
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
                            <p className="text-sm font-medium">{result.kitab}</p>
                            <p className="mono text-muted text-[11px]">{t('ruj.results.score', { score: n(Number(result.score.toFixed(2))) })}</p>
                          </div>
                          <p className="text-muted mono mt-0.5 text-xs">{result.ref}</p>
                          <p className="arabic-sm mt-3" lang="ar" dir="rtl">{source.arab}</p>
                          <p className="text-muted mt-2 max-w-[72ch] text-sm leading-relaxed">{translation}</p>
                          <Link
                            to="/app/sumber/$sourceId"
                            params={{ sourceId: result.source_id }}
                            className="link-underline mt-2 inline-flex min-h-11 items-center text-sm font-medium"
                          >
                            {t('ruj.results.open')}
                          </Link>
                        </div>
                      </article>
                    )
                  })}
                </div>
              )}
            </>
          ) : null}

          {state.status === 'idle' ? (
            <div className="mt-7">
              <p className="text-muted text-xs">{t('ui.ruj.examples')}</p>
              <div className="mt-2 flex flex-wrap gap-2">
                {[1, 2, 3].map((i) => {
                  const example = t(`ui.ruj.example.${i}`)
                  return (
                    <GlassButton
                      key={i}
                      size="md"
                      material="clear"
                      className="h-auto min-h-11 rounded-lg !px-4 py-2.5 !whitespace-normal text-sm"
                      icon={<HugeiconsIcon icon={Search01Icon} />}
                      iconPosition="start"
                      onClick={() => runExample(example)}
                    >
                      {example}
                    </GlassButton>
                  )
                })}
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  )
}
