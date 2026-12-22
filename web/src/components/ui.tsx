import { HugeiconsIcon } from '@hugeicons/react'
import { Alert01Icon, CheckmarkCircle02Icon } from '@hugeicons/core-free-icons'
import { Link, useNavigate } from '@tanstack/react-router'
import { useState, type ReactNode } from 'react'
import { GlassDialog, GlassDialogClose, GlassDialogContent, GlassDialogDescription, GlassDialogFooter, GlassDialogIcon, GlassDialogTitle } from '@/components/liquid-glass/glass-dialog'
import { GlassPopover, GlassPopoverContent, GlassPopoverTitle, GlassPopoverTrigger } from '@/components/liquid-glass/glass-popover'
import { useT } from '@/i18n'
import { useApp } from '@/lib/app-context'

export function Panel({ children, className = '', soft = false, ...rest }: { children: ReactNode; className?: string; soft?: boolean } & React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={`${soft ? 'panel-soft' : 'panel'} ${className}`} {...rest}>
      {children}
    </div>
  )
}

export function QuotaBar({
  label,
  pct,
  value,
  resetLabel,
  note,
  tone = 'accent',
}: {
  label: string
  pct: number
  value?: string
  resetLabel?: string
  note?: string
  tone?: 'accent' | 'gold'
}) {
  const { t } = useT()
  const clamped = Math.min(100, Math.max(0, Math.round(pct)))
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-sm font-medium">{label}</span>
        {value ? <span className="mono text-muted text-xs">{value}</span> : null}
      </div>
      <div className="quota-track mt-2" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={clamped}>
        <div className="quota-fill" data-tone={tone} style={{ width: `${clamped}%` }} />
      </div>
      {note ? <p className="text-muted mt-1.5 text-xs">{note}</p> : null}
      {resetLabel ? <p className="text-muted mt-1.5 text-xs">{resetLabel}</p> : null}
    </div>
  )
}

export function QuotaPopover() {
  const { quota } = useApp()
  const { t } = useT()
  const [open, setOpen] = useState(false)
  const dailyPct = Math.round(quota.daily.remaining_pct)
  const weeklyPct = Math.round(quota.weekly.remaining_pct)
  const subscribed = quota.subscription.active
  const rolloverPct = quota.weekly.limit_usd > 0 ? Math.round((quota.weekly.rollover_usd / quota.weekly.limit_usd) * 100) : 0
  return (
    <GlassPopover from="bottom" open={open} onOpenChange={setOpen}>
      <GlassPopoverTrigger
        className="!px-2.5 sm:!px-4"
        aria-label={`${t('ui.quota.detail')}: ${t('quota.daily')} ${dailyPct}%, ${t('quota.weekly')} ${weeklyPct}%`}
      >
        <span className="inline-flex items-center gap-1.5">
          {/* Below 20% a quiet dot marks the state; the label stays in the normal ink colour. */}
          {dailyPct < 20 || weeklyPct < 20 ? <span className="status-dot" data-status="failed" aria-hidden /> : null}
          <span className="mono flex flex-col text-start text-[10.5px] leading-[1.35] sm:text-[11px]">
            <span className="whitespace-nowrap">{t('quota.daily.short')} {dailyPct}%</span>
            <span className="whitespace-nowrap">{t('quota.weekly.short')} {weeklyPct}%</span>
          </span>
        </span>
      </GlassPopoverTrigger>
      {/* `over="edge"` instead of the default centred popover: centred turns off flip-y, so the topbar quota card was clipped above the viewport. `sideOffset` keeps the card below the trigger instead of covering the topbar. */}
      <GlassPopoverContent over="edge" side="bottom" align="end" sideOffset={8} className="w-[min(20rem,calc(100vw-2rem))]">
        <GlassPopoverTitle>{t(`quota.plan.${quota.plan}`)}</GlassPopoverTitle>
        <div className="flex flex-col gap-4 pt-1">
          <QuotaBar
            label={t('quota.daily')}
            pct={dailyPct}
            value={t('quota.remaining', { pct: dailyPct })}
            resetLabel={t('quota.reset_daily')}
          />
          <QuotaBar
            label={t('quota.weekly')}
            pct={weeklyPct}
            value={t('quota.remaining', { pct: weeklyPct })}
            resetLabel={t('quota.reset_weekly')}
            note={quota.weekly.rollover_usd > 0 ? `${t('quota.rollover')} · +${rolloverPct}%` : undefined}
          />
          <Link
            to="/app/langganan"
            onClick={() => setOpen(false)}
            className="link-underline inline-flex min-h-11 items-center self-start text-sm font-medium"
          >
            {subscribed ? t('nav.langganan') : t('ui.quota.plans')}
          </Link>
        </div>
      </GlassPopoverContent>
    </GlassPopover>
  )
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel,
  cancelLabel,
  onConfirm,
  onCancel,
  icon,
}: {
  open: boolean
  title: string
  description?: string
  confirmLabel: string
  cancelLabel: string
  onConfirm: () => void
  onCancel: () => void
  icon?: ReactNode
}) {
  return (
    <GlassDialog alert open={open} onOpenChange={(next) => { if (!next) onCancel() }}>
      <GlassDialogContent>
        {icon ? <GlassDialogIcon>{icon}</GlassDialogIcon> : null}
        <GlassDialogTitle>{title}</GlassDialogTitle>
        {description ? <GlassDialogDescription>{description}</GlassDialogDescription> : null}
        <GlassDialogFooter>
          <GlassDialogClose onClick={onCancel}>{cancelLabel}</GlassDialogClose>
          <GlassDialogClose variant="solid" className="btn-primary-tint" onClick={onConfirm}>{confirmLabel}</GlassDialogClose>
        </GlassDialogFooter>
      </GlassDialogContent>
    </GlassDialog>
  )
}

export function LockedDialog({
  title,
  body,
  ctaLabel,
  backLabel,
  onCta,
  onBack,
  icon,
}: {
  title: string
  body: string
  ctaLabel: string
  backLabel: string
  onCta: () => void
  onBack: () => void
  icon?: ReactNode
}) {
  return (
    <GlassDialog alert open onOpenChange={() => {}} dismissible={false}>
      <GlassDialogContent>
        <GlassDialogIcon>{icon ?? <HugeiconsIcon icon={Alert01Icon} />}</GlassDialogIcon>
        <GlassDialogTitle>{title}</GlassDialogTitle>
        <GlassDialogDescription>{body}</GlassDialogDescription>
        <GlassDialogFooter>
          <GlassDialogClose onClick={onBack}>{backLabel}</GlassDialogClose>
          <GlassDialogClose variant="solid" className="btn-primary-tint" onClick={onCta}>{ctaLabel}</GlassDialogClose>
        </GlassDialogFooter>
      </GlassDialogContent>
    </GlassDialog>
  )
}

export function QuotaDialog() {
  const { quotaDialog, dismissQuotaDialog } = useApp()
  const { t, resetTime } = useT()
  const navigate = useNavigate()
  if (!quotaDialog) return null
  const anon = quotaDialog.error === 'anon_limit'
  const windowKey = quotaDialog.window === 'daily' ? 'quota.daily' : 'quota.weekly'
  return (
    <GlassDialog alert open onOpenChange={(next) => { if (!next) dismissQuotaDialog() }}>
      <GlassDialogContent>
        <GlassDialogIcon><HugeiconsIcon icon={Alert01Icon} /></GlassDialogIcon>
        <GlassDialogTitle>{anon ? t('anon.limit.title') : t(windowKey)}</GlassDialogTitle>
        <GlassDialogDescription>{anon ? t('anon.limit.body') : t(`quota.exhausted.${quotaDialog.window}`)}</GlassDialogDescription>
        <p className="text-muted text-sm">{t('quota.reset_at', { time: resetTime(quotaDialog.reset_at) })}</p>
        {anon ? <p className="text-muted text-sm">{t('anon.limit.wait', { time: resetTime(quotaDialog.reset_at) })}</p> : null}
        <GlassDialogFooter>
          <GlassDialogClose onClick={dismissQuotaDialog}>{t('common.close')}</GlassDialogClose>
          {anon ? (
            <GlassDialogClose variant="solid" className="btn-primary-tint" onClick={() => { dismissQuotaDialog(); navigate({ to: '/login', search: { next: '/app/chat' } }) }}>{t('anon.limit.cta')}</GlassDialogClose>
          ) : (
            <GlassDialogClose variant="solid" className="btn-primary-tint" onClick={() => { dismissQuotaDialog(); navigate({ to: '/app/langganan' }) }}>{t('ui.quota.plans')}</GlassDialogClose>
          )}
        </GlassDialogFooter>
      </GlassDialogContent>
    </GlassDialog>
  )
}

export function MergeNotice() {
  const { mergeNotice, dismissMergeNotice } = useApp()
  const { t } = useT()
  if (!mergeNotice) return null
  return (
    <GlassDialog open onOpenChange={(next) => { if (!next) dismissMergeNotice() }}>
      <GlassDialogContent>
        <GlassDialogIcon><HugeiconsIcon icon={CheckmarkCircle02Icon} /></GlassDialogIcon>
        <GlassDialogTitle>{t('ui.merge.title')}</GlassDialogTitle>
        <GlassDialogDescription>{t('anon.merge.ok')}</GlassDialogDescription>
        <GlassDialogFooter>
          <GlassDialogClose variant="solid" className="btn-primary-tint" onClick={dismissMergeNotice}>{t('common.close')}</GlassDialogClose>
        </GlassDialogFooter>
      </GlassDialogContent>
    </GlassDialog>
  )
}

export function EmptyState({ title, body, action, icon, children }: { title: string; body?: string; action?: ReactNode; icon?: ReactNode; children?: ReactNode }) {
  return (
    <div className="my-auto flex flex-col items-center justify-center px-4 py-10 text-center sm:px-6">
      {icon ? (
        <div className="panel-soft mb-5 flex size-11 items-center justify-center rounded-full">
          {icon}
        </div>
      ) : null}
      <p className="text-lg font-semibold tracking-[-0.015em] sm:text-xl">{title}</p>
      {body ? <p className="text-muted mt-2.5 max-w-[46ch] text-sm leading-relaxed sm:text-[15px]">{body}</p> : null}
      {action ? <div className="mt-5">{action}</div> : null}
      {children ? <div className="mt-7 w-full max-w-[560px]">{children}</div> : null}
    </div>
  )
}
