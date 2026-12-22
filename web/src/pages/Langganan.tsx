import { HugeiconsIcon } from '@hugeicons/react'
import {
  CheckmarkCircle02Icon,
  CreditCardIcon,
  Link01Icon,
  LockIcon,
  Wallet01Icon,
} from '@hugeicons/core-free-icons'
import { useNavigate } from '@tanstack/react-router'
import { useState, type FormEvent } from 'react'
import { GlassButton } from '@/components/liquid-glass'
import { Checkbox } from '@/components/liquid-glass/controls/Checkbox'
import { GlassDialog, GlassDialogClose, GlassDialogContent, GlassDialogDescription, GlassDialogFooter, GlassDialogIcon, GlassDialogTitle } from '@/components/liquid-glass/glass-dialog'
import { GlassInput } from '@/components/liquid-glass/glass-input'
import { toast } from '@/components/liquid-glass/glass-toast'
import { LockedDialog, Panel, QuotaBar } from '@/components/ui'
import { useT } from '@/i18n'
import { useApp } from '@/lib/app-context'
import { DONATION_MAX_IDR, DONATION_MIN_IDR, PLANS, type SubscriptionTier } from '@/lib/pricing'
import type { BillingRow } from '@/lib/data'

type Payment = { id: string; kind: 'subscription' | 'donation'; tier: SubscriptionTier | null; amount: number; status: 'pending' | 'paid' }

const TIERS: SubscriptionTier[] = ['basic', 'plus']
// Mock iPaymu QRIS service fee, same flat amount the checkout used before.
const QRIS_FEE_IDR = 1830

export function LanggananPage() {
  const { t, n, rupiah, date } = useT()
  const { isGuest, quota, billing, addBilling, updateBilling, activateSubscription } = useApp()
  const navigate = useNavigate()
  const [pledge, setPledge] = useState(false)
  const [pledgeOpen, setPledgeOpen] = useState(false)
  const [payment, setPayment] = useState<Payment | null>(null)
  const [amount, setAmount] = useState('')
  const [email, setEmail] = useState('')
  const [message, setMessage] = useState('')
  const [donationError, setDonationError] = useState<string | null>(null)

  if (isGuest) {
    return (
      <LockedDialog
        title={t('anon.login.required')}
        body={t('anon.banner')}
        ctaLabel={t('anon.banner.cta')}
        backLabel={t('muh.locked.back')}
        onCta={() => navigate({ to: '/login', search: { next: '/app/langganan' } })}
        onBack={() => navigate({ to: '/app/chat' })}
        icon={<HugeiconsIcon icon={LockIcon} />}
      />
    )
  }

  const currentTier = quota.subscription.active ? quota.subscription.tier : null
  const hasExpired = billing.some((b) => b.kind === 'subscription' && b.status === 'expired')
  const weekly = quota.weekly
  const dailyPct = Math.round(quota.daily.remaining_pct)
  const weeklyPct = Math.round(weekly.remaining_pct)
  const rolloverPct = weekly.limit_usd > 0 ? Math.round((weekly.rollover_usd / weekly.limit_usd) * 100) : 0

  const startPayment = (kind: 'subscription' | 'donation', tier: SubscriptionTier | null, value: number, fee: number) => {
    const id = addBilling({ kind, tier, amount_idr: value, fee_idr: fee, status: 'pending' })
    setPayment({ id, kind, tier, amount: value + fee, status: 'pending' })
    window.setTimeout(() => {
      updateBilling(id, { status: 'paid', paid_at: new Date().toISOString() })
      if (kind === 'subscription' && tier) activateSubscription(tier)
      setPayment((prev) => (prev && prev.id === id ? { ...prev, status: 'paid' } : prev))
      toast.success(kind === 'subscription' ? t('ui.sub.done') : t('ui.donate.done'))
    }, 2600)
  }

  const subscribe = (tier: SubscriptionTier) => {
    if (!pledge) return
    startPayment('subscription', tier, PLANS[tier].price_idr, QRIS_FEE_IDR)
  }

  const donate = (event: FormEvent) => {
    event.preventDefault()
    setDonationError(null)
    if (!pledge) return setDonationError(t('ui.pledge.required'))
    const value = Number(amount || 0)
    if (!Number.isFinite(value) || value < DONATION_MIN_IDR || value > DONATION_MAX_IDR) {
      return setDonationError(t('ui.amount.invalid', { min: rupiah(DONATION_MIN_IDR), max: rupiah(DONATION_MAX_IDR) }))
    }
    if (!email.trim()) return setDonationError(t('ui.required'))
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) return setDonationError(t('ui.invalid.email'))
    if (message.length > 500) return setDonationError(t('common.error'))
    startPayment('donation', null, value, 0)
  }

  return (
    <div className="scroll-thin h-full overflow-x-hidden overflow-y-auto">
      <div className="mx-auto w-full max-w-[1040px] px-4 py-5 sm:px-6 sm:py-7">
        <Panel className="p-4 sm:p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="h3">{t('bill.plan', { plan: t(`quota.plan.${quota.plan}`) })}</h2>
            {quota.subscription.active && quota.subscription.period_end ? (
              <span className="panel-soft inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs">
                <HugeiconsIcon icon={CheckmarkCircle02Icon} className="size-3.5" />
                {t('bill.active', { date: date(quota.subscription.period_end) })}
              </span>
            ) : hasExpired ? (
              <span className="text-muted text-xs">{t('bill.expired')}</span>
            ) : null}
          </div>
          <div className="mt-5 grid max-w-[680px] grid-cols-1 gap-5 sm:grid-cols-2 sm:gap-8">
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
              note={weekly.rollover_usd > 0 ? `${t('quota.rollover')} · +${n(rolloverPct)}%` : undefined}
            />
          </div>
          <p className="text-muted mt-4 text-xs leading-relaxed">{t('quota.daily.rule')}</p>
        </Panel>

        <div className="panel-soft mt-3 flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <Checkbox label={t('bill.pledge.check')} checked={pledge} onChange={setPledge} size="md" />
          </div>
          <button type="button" className="link-underline inline-flex min-h-11 shrink-0 items-center text-sm font-medium" onClick={() => setPledgeOpen(true)}>
            {t('bill.pledge.link')}
          </button>
        </div>

        <div className="mt-3 grid grid-cols-1 gap-3 lg:grid-cols-2">
          {TIERS.map((tier) => {
            const active = currentTier === tier
            const downgrade = tier === 'basic' && currentTier === 'plus'
            return (
              <Panel key={tier} className="flex flex-col p-4 sm:p-5">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <h2 className="h3">{t(`bill.${tier}.title`)}</h2>
                  {tier === 'plus' && !active ? (
                    <span className="panel-soft inline-flex items-center rounded-full px-2.5 py-1 text-[11px]">{t('bill.plus.tag')}</span>
                  ) : null}
                </div>
                <p className="text-muted mt-1 text-sm leading-relaxed">{t(`bill.${tier}.benefit`)}</p>
                <div className="mt-auto pt-5">
                  {active ? (
                    <p className="text-muted flex items-center gap-2 text-sm">
                      <HugeiconsIcon icon={CheckmarkCircle02Icon} className="size-4" />
                      {t('bill.active', { date: date(quota.subscription.period_end ?? new Date()) })}
                    </p>
                  ) : (
                    <GlassButton
                      size="lg"
                      material="tinted"
                      className="btn-primary-tint w-full"
                      icon={<HugeiconsIcon icon={CreditCardIcon} />}
                      iconPosition="start"
                      disabled={!pledge || downgrade}
                      onClick={() => subscribe(tier)}
                    >
                      {t(`bill.${tier}.cta`)}
                    </GlassButton>
                  )}
                </div>
              </Panel>
            )
          })}
        </div>

        <div className="mt-3 flex flex-col gap-1.5 px-1">
          <p className="text-muted text-xs leading-relaxed">{t('bill.fee')}</p>
          <p className="text-muted text-xs leading-relaxed">{t('bill.rollover.note')}</p>
        </div>

        <Panel className="mt-6 p-4 sm:p-5">
          <h2 className="h3">{t('bill.donasi.title')}</h2>
          <p className="text-muted mt-1 text-sm leading-relaxed">{t('bill.donasi.note')}</p>

          <form className="mt-4 flex max-w-[640px] flex-col gap-4" onSubmit={donate} noValidate>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="donation-amount" className="mb-2 block px-1 text-sm font-medium">{t('bill.donasi.amount')}</label>
                <GlassInput
                  id="donation-amount"
                  size="lg"
                  inputMode="numeric"
                  value={amount}
                  onValueChange={(value) => setAmount(String(value).replace(/[^\d]/g, ''))}
                  clearLabel={t('common.close')}
                  start={<span className="text-xs font-medium">Rp</span>}
                  className="w-full"
                />
              </div>
              <div>
                <label htmlFor="donation-email" className="mb-2 block px-1 text-sm font-medium">{t('bill.donasi.email')}</label>
                <GlassInput
                  id="donation-email"
                  size="lg"
                  type="email"
                  value={email}
                  onValueChange={(value) => setEmail(String(value))}
                  clearLabel={t('common.close')}
                  className="w-full"
                />
              </div>
            </div>
            <div>
              <label htmlFor="donation-message" className="mb-2 block px-1 text-sm font-medium">{t('bill.donasi.message')}</label>
              <textarea
                id="donation-message"
                className="field-plain min-h-[5.5rem] resize-y"
                value={message}
                maxLength={500}
                onChange={(event) => setMessage(event.target.value)}
              />
              <p className="text-muted mono mt-1.5 px-1 text-[11px]">{n(message.length)} / 500</p>
            </div>
            {donationError ? <p className="px-1 text-xs" role="alert">{donationError}</p> : null}
            <GlassButton
              type="submit"
              size="lg"
              material="tinted"
              className="btn-primary-tint w-full sm:w-auto sm:self-start"
              icon={<HugeiconsIcon icon={Wallet01Icon} />}
              iconPosition="start"
              disabled={!pledge}
            >
              {t('bill.donasi.cta')}
            </GlassButton>
          </form>
        </Panel>

        <section className="mt-7" aria-labelledby="history-title">
          <h2 id="history-title" className="h2">{t('bill.history')}</h2>
          {billing.length === 0 ? (
            <Panel className="mt-3 px-4 py-8 text-center">
              <p className="text-muted text-sm">{t('bill.history.empty')}</p>
            </Panel>
          ) : (
            <Panel className="mt-3 overflow-hidden">
              <ul>
                {billing.map((row, index) => (
                  <li key={row.id} className={`flex flex-col gap-2 px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between ${index > 0 ? 'border-t' : ''}`} style={{ borderColor: 'var(--gb-border)' }}>
                    <div className="min-w-0">
                      <p className="text-sm font-medium">
                        {row.kind === 'subscription' ? (row.tier ? t(`quota.plan.${row.tier}`) : t('ui.bill.sub')) : t('ui.bill.donation')}
                      </p>
                      <p className="text-muted mono mt-0.5 text-xs">{date(row.paid_at ?? row.created_at, { day: 'numeric', month: 'short', year: 'numeric' })}</p>
                    </div>
                    <div className="flex items-center justify-between gap-4 sm:justify-end">
                      <span className="mono text-sm">{rupiah(row.amount_idr + row.fee_idr)}</span>
                      <span className="panel-soft inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px]">
                        <span className="status-dot" data-status={row.status === 'paid' ? 'embedded' : row.status === 'pending' ? 'pending' : 'failed'} aria-hidden />
                        {t(`bill.status.${row.status}`)}
                      </span>
                    </div>
                  </li>
                ))}
              </ul>
            </Panel>
          )}
        </section>
      </div>

      <GlassDialog open={pledgeOpen} onOpenChange={(next) => { if (!next) setPledgeOpen(false) }}>
        <GlassDialogContent>
          <GlassDialogIcon><HugeiconsIcon icon={LockIcon} /></GlassDialogIcon>
          <GlassDialogTitle>{t('ui.pledge.title')}</GlassDialogTitle>
          <GlassDialogDescription>{t('ui.pledge.body')}</GlassDialogDescription>
          <GlassDialogFooter>
            <GlassDialogClose variant="solid" className="btn-primary-tint" onClick={() => setPledgeOpen(false)}>{t('common.close')}</GlassDialogClose>
          </GlassDialogFooter>
        </GlassDialogContent>
      </GlassDialog>

      <GlassDialog open={Boolean(payment)} onOpenChange={(next) => { if (!next) setPayment(null) }}>
        <GlassDialogContent>
          <GlassDialogIcon>
            <HugeiconsIcon icon={payment?.status === 'paid' ? CheckmarkCircle02Icon : CreditCardIcon} />
          </GlassDialogIcon>
          <GlassDialogTitle>{payment?.status === 'paid' ? (payment.kind === 'subscription' ? t('ui.sub.done') : t('bill.donasi.thanks')) : t('bill.pay.title')}</GlassDialogTitle>
          {payment?.status === 'pending' ? (
            <>
              <GlassDialogDescription>{t('bill.pay.body')}</GlassDialogDescription>
              <p className="text-muted mono text-sm">{rupiah(payment.amount)}</p>
              <p className="text-muted flex items-center gap-2 text-xs">
                <span className="status-dot" data-status="pending" aria-hidden />
                {t('ui.pay.pending')}
              </p>
            </>
          ) : payment?.status === 'paid' && payment.kind === 'subscription' ? (
            <GlassDialogDescription>
              {quota.subscription.period_end ? t('bill.active', { date: date(quota.subscription.period_end) }) : t('ui.sub.done')}
            </GlassDialogDescription>
          ) : null}
          {payment?.status === 'pending' ? (
            <GlassButton asChild size="md" material="tinted" className="btn-primary-tint" icon={<HugeiconsIcon icon={Link01Icon} />} iconPosition="start">
              <a href="https://pay.ipaymu.com/" target="_blank" rel="noreferrer">{t('bill.pay.open')}</a>
            </GlassButton>
          ) : null}
          <GlassDialogFooter>
            <GlassDialogClose variant={payment?.status === 'paid' ? 'solid' : 'quiet'} onClick={() => setPayment(null)}>{t('common.close')}</GlassDialogClose>
          </GlassDialogFooter>
        </GlassDialogContent>
      </GlassDialog>
    </div>
  )
}
