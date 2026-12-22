import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { SEED_BILLING, SEED_EVALUATIONS, SEED_MEMORY, SEED_SESSIONS, type BillingRow, type Evaluation, type Message, type Session } from './data'
import { PLANS, USD_IDR_RATE, type PlanId, type SubscriptionTier } from './pricing'

export type User = { name: string; email: string }
export type Quota = {
  plan: PlanId
  daily: { remaining_pct: number; reset_at: string }
  weekly: {
    remaining_pct: number
    reset_at: string
    rollover_usd: number
    base_limit_usd: number
    limit_usd: number
    used_usd: number
  }
  subscription: { active: boolean; tier: SubscriptionTier | null; period_end: string | null }
}
export type QuotaWindow = 'daily' | 'weekly'
export type QuotaError = 'quota_exhausted' | 'anon_limit'
export type QuotaBlock = { error: QuotaError; window: QuotaWindow; reset_at: string }
export type MemoryStore = { user: { content: string; used: number; limit: number }; notes: { content: string; used: number; limit: number } }

const STORE = 'gabriel_state_v1'

const usd = (idr: number) => idr / USD_IDR_RATE

function nextDailyReset() {
  const d = new Date()
  d.setDate(d.getDate() + 1)
  d.setHours(0, 0, 0, 0)
  return d.toISOString()
}

function nextWeeklyReset() {
  const d = new Date()
  const day = d.getDay()
  d.setDate(d.getDate() + (day === 1 ? 7 : (8 - day) % 7))
  d.setHours(0, 0, 0, 0)
  return d.toISOString()
}

// The daily allowance is always 50% of the effective weekly limit (base + rollover).
function buildQuota(plan: PlanId, weeklyPct: number, opts: { dailyPct?: number; rolloverIdr?: number; periodEnd?: string } = {}): Quota {
  const base = usd(PLANS[plan].weekly_idr)
  const rollover = usd(opts.rolloverIdr ?? 0)
  const limit = base + rollover
  const subscribed = plan === 'basic' || plan === 'plus'
  return {
    plan,
    daily: { remaining_pct: opts.dailyPct ?? weeklyPct, reset_at: nextDailyReset() },
    weekly: {
      remaining_pct: weeklyPct,
      reset_at: nextWeeklyReset(),
      rollover_usd: rollover,
      base_limit_usd: base,
      limit_usd: limit,
      used_usd: limit * (1 - weeklyPct / 100),
    },
    subscription: { active: subscribed, tier: subscribed ? plan : null, period_end: opts.periodEnd ?? null },
  }
}

function withPct(quota: Quota, weeklyPct: number, dailyPct: number): Quota {
  return {
    ...quota,
    daily: { ...quota.daily, remaining_pct: dailyPct },
    weekly: { ...quota.weekly, remaining_pct: weeklyPct, used_usd: quota.weekly.limit_usd * (1 - weeklyPct / 100) },
  }
}

// A finished week rolls its leftover into the next one for subscribers only, capped at 2× the weekly allowance.
// A finished day simply refills the daily window; it always derives from the current weekly limit.
function rollWindows(quota: Quota): Quota {
  const now = Date.now()
  let next = quota
  if (Date.parse(next.weekly.reset_at) <= now) {
    const plan = PLANS[next.plan]
    const leftover = next.weekly.limit_usd * (next.weekly.remaining_pct / 100)
    const rolloverIdr = plan.rollover ? Math.min(leftover, usd(plan.rollover_max_idr)) * USD_IDR_RATE : 0
    next = buildQuota(next.plan, 100, { rolloverIdr, periodEnd: next.subscription.period_end ?? undefined })
  }
  if (Date.parse(next.daily.reset_at) <= now) {
    next = { ...next, daily: { remaining_pct: 100, reset_at: nextDailyReset() } }
  }
  return next
}

// Mock-only: `?quota=12` forces both windows; `&daily=90` overrides the daily window only.
function forcedPct(name: 'quota' | 'daily'): number | null {
  try {
    const hashQuery = window.location.hash.split('?')[1] ?? ''
    const raw = new URLSearchParams(window.location.search).get(name) ?? new URLSearchParams(hashQuery).get(name)
    if (raw === null) return null
    const value = Number(raw)
    return Number.isFinite(value) ? Math.min(100, Math.max(0, Math.round(value))) : null
  } catch {
    return null
  }
}

function isQuota(value: unknown): value is Quota {
  if (!value || typeof value !== 'object') return false
  const q = value as Partial<Quota>
  return (
    typeof q.plan === 'string' &&
    q.plan in PLANS &&
    typeof q.daily?.remaining_pct === 'number' &&
    typeof q.daily?.reset_at === 'string' &&
    typeof q.weekly?.remaining_pct === 'number' &&
    Boolean(q.subscription)
  )
}

function guestQuota(): Quota {
  return buildQuota('anon', 60, { dailyPct: 80 })
}

function freeQuota(): Quota {
  return buildQuota('free', 82, { dailyPct: 90 })
}

type Persisted = {
  user: User | null
  quota: Quota
  sessions: Session[]
  evaluations: Evaluation[]
  memory: MemoryStore
  billing: BillingRow[]
}

function seedPersisted(): Persisted {
  return {
    user: null,
    quota: guestQuota(),
    sessions: SEED_SESSIONS,
    evaluations: SEED_EVALUATIONS,
    memory: SEED_MEMORY,
    billing: SEED_BILLING,
  }
}

function load(): Persisted {
  const base = seedPersisted()
  let next = base
  try {
    const raw = localStorage.getItem(STORE)
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<Persisted>
      const stored: unknown = parsed.quota
      next = {
        user: parsed.user ?? null,
        // State written before the daily window existed is dropped; signed-in users keep the free plan.
        quota: isQuota(stored) ? rollWindows(stored) : parsed.user ? freeQuota() : base.quota,
        sessions: parsed.sessions?.length ? parsed.sessions : base.sessions,
        evaluations: parsed.evaluations ?? base.evaluations,
        memory: parsed.memory ?? base.memory,
        billing: parsed.billing ?? base.billing,
      }
    }
  } catch {
    /* storage may be unavailable or hold an older shape */
  }
  const forcedWeekly = forcedPct('quota')
  const forcedDaily = forcedPct('daily')
  if (forcedWeekly === null && forcedDaily === null) return next
  const weekly = forcedWeekly ?? next.quota.weekly.remaining_pct
  return { ...next, quota: withPct(next.quota, weekly, forcedDaily ?? weekly) }
}

type AppValue = {
  user: User | null
  isGuest: boolean
  quota: Quota
  sessions: Session[]
  evaluations: Evaluation[]
  memory: MemoryStore
  billing: BillingRow[]
  theme: 'light' | 'dark'
  setTheme: (theme: 'light' | 'dark') => void
  toggleTheme: () => void
  login: (user?: User) => void
  logout: () => void
  mergeNotice: boolean
  dismissMergeNotice: () => void
  quotaDialog: QuotaBlock | null
  dismissQuotaDialog: () => void
  consumeQuota: (costUsd: number) => QuotaBlock | null
  createSession: (title: string) => string
  appendMessage: (sessionId: string, message: Message) => void
  updateMessage: (sessionId: string, messageId: string, patch: Partial<Message>) => void
  renameSession: (sessionId: string, title: string) => void
  deleteSession: (sessionId: string) => void
  saveEvaluation: (input: Omit<Evaluation, 'id' | 'embed_status'> & { id?: string; embed_status?: Evaluation['embed_status'] }) => string
  deleteEvaluation: (id: string) => void
  retryEvaluation: (id: string) => void
  setEvaluationStatus: (id: string, status: Evaluation['embed_status']) => void
  clearMemory: () => void
  addBilling: (row: Omit<BillingRow, 'id' | 'created_at'>) => string
  updateBilling: (id: string, patch: Partial<BillingRow>) => void
  activateSubscription: (tier: SubscriptionTier) => void
  resetDemo: () => void
}

const AppContext = createContext<AppValue | null>(null)

export function AppProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<Persisted>(load)
  const [theme, setThemeState] = useState<'light' | 'dark'>(() => (document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light'))
  const [mergeNotice, setMergeNotice] = useState(false)
  const [quotaDialog, setQuotaDialog] = useState<QuotaBlock | null>(null)

  useEffect(() => {
    try {
      localStorage.setItem(STORE, JSON.stringify(state))
    } catch {
      /* storage may be unavailable */
    }
  }, [state])

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    try {
      localStorage.setItem('gabriel_theme', theme)
    } catch {
      /* noop */
    }
  }, [theme])

  const setTheme = useCallback((next: 'light' | 'dark') => setThemeState(next), [])
  const toggleTheme = useCallback(() => setThemeState((t) => (t === 'dark' ? 'light' : 'dark')), [])

  const login = useCallback((user?: User) => {
    setState((prev) => {
      const nextUser = user ?? { name: 'Karel', email: 'karel@contoh.id' }
      const migrated = prev.sessions.length > 0 || prev.evaluations.length > 0
      if (migrated) setMergeNotice(true)
      return { ...prev, user: nextUser, quota: freeQuota() }
    })
  }, [])

  const logout = useCallback(() => {
    setState((prev) => ({ ...prev, user: null, quota: guestQuota(), sessions: SEED_SESSIONS, evaluations: SEED_EVALUATIONS, memory: SEED_MEMORY, billing: SEED_BILLING }))
  }, [])

  const consumeQuota = useCallback((costUsd: number): QuotaBlock | null => {
    const { daily, weekly } = state.quota
    const pctOf = (limit: number) => (limit > 0 ? (costUsd / limit) * 100 : 100)
    // Both windows need headroom: daily (50% of the effective weekly limit) first, then weekly.
    const window: QuotaWindow | null =
      daily.remaining_pct <= 0 || pctOf(weekly.limit_usd * 0.5) > daily.remaining_pct
        ? 'daily'
        : weekly.remaining_pct <= 0 || pctOf(weekly.limit_usd) > weekly.remaining_pct
          ? 'weekly'
          : null
    if (window) {
      const block: QuotaBlock = {
        error: state.user ? 'quota_exhausted' : 'anon_limit',
        window,
        reset_at: window === 'daily' ? daily.reset_at : weekly.reset_at,
      }
      setQuotaDialog(block)
      return block
    }
    // One decimal in storage so small costs still add up; the UI rounds to a whole percent.
    const round1 = (value: number) => Math.max(0, Math.round(value * 10) / 10)
    setState((prev) => {
      const w = prev.quota.weekly
      const d = prev.quota.daily
      const remaining = round1(w.remaining_pct - pctOf(w.limit_usd))
      const dailyRemaining = round1(d.remaining_pct - pctOf(w.limit_usd * 0.5))
      return {
        ...prev,
        quota: {
          ...prev.quota,
          daily: { ...d, remaining_pct: dailyRemaining },
          weekly: { ...w, remaining_pct: remaining, used_usd: w.limit_usd * (1 - remaining / 100) },
        },
      }
    })
    return null
  }, [state.quota, state.user])

  const createSession = useCallback((title: string) => {
    const id = `s-${Date.now().toString(36)}`
    const now = new Date().toISOString()
    setState((prev) => ({
      ...prev,
      sessions: [{ id, title, summary: '', updated_at: now, message_count: 0, messages: [] }, ...prev.sessions],
    }))
    return id
  }, [])

  const appendMessage = useCallback((sessionId: string, message: Message) => {
    setState((prev) => ({
      ...prev,
      sessions: prev.sessions.map((s) =>
        s.id === sessionId ? { ...s, messages: [...s.messages, message], message_count: s.message_count + 1, updated_at: new Date().toISOString() } : s,
      ),
    }))
  }, [])

  const updateMessage = useCallback((sessionId: string, messageId: string, patch: Partial<Message>) => {
    setState((prev) => ({
      ...prev,
      sessions: prev.sessions.map((s) =>
        s.id === sessionId ? { ...s, messages: s.messages.map((m) => (m.id === messageId ? { ...m, ...patch } : m)) } : s,
      ),
    }))
  }, [])

  const renameSession = useCallback((sessionId: string, title: string) => {
    setState((prev) => ({ ...prev, sessions: prev.sessions.map((s) => (s.id === sessionId ? { ...s, title } : s)) }))
  }, [])

  const deleteSession = useCallback((sessionId: string) => {
    setState((prev) => ({ ...prev, sessions: prev.sessions.filter((s) => s.id !== sessionId) }))
  }, [])

  const saveEvaluation = useCallback((input: Omit<Evaluation, 'id' | 'embed_status'> & { id?: string; embed_status?: Evaluation['embed_status'] }) => {
    const id = input.id ?? `e-${Date.now().toString(36)}`
    setState((prev) => {
      const existing = prev.evaluations.find((e) => e.eval_date === input.eval_date && e.id !== input.id)
      const next: Evaluation = {
        ...input,
        id: existing?.id ?? id,
        embed_status: input.embed_status ?? 'pending',
      }
      const rest = prev.evaluations.filter((e) => e.id !== next.id && !(existing && e.id === existing.id))
      return { ...prev, evaluations: [next, ...rest] }
    })
    return id
  }, [])

  const deleteEvaluation = useCallback((id: string) => {
    setState((prev) => ({ ...prev, evaluations: prev.evaluations.filter((e) => e.id !== id) }))
  }, [])

  const retryEvaluation = useCallback((id: string) => {
    setState((prev) => ({
      ...prev,
      evaluations: prev.evaluations.map((e) => (e.id === id ? { ...e, embed_status: 'pending', embed_error: undefined } : e)),
    }))
  }, [])

  const setEvaluationStatus = useCallback((id: string, status: Evaluation['embed_status']) => {
    setState((prev) => ({
      ...prev,
      evaluations: prev.evaluations.map((e) => (e.id === id ? { ...e, embed_status: status, embed_error: undefined } : e)),
    }))
  }, [])

  const clearMemory = useCallback(() => {
    setState((prev) => ({
      ...prev,
      memory: {
        user: { ...prev.memory.user, content: '', used: 0 },
        notes: { ...prev.memory.notes, content: '', used: 0 },
      },
    }))
  }, [])

  const addBilling = useCallback((row: Omit<BillingRow, 'id' | 'created_at'>) => {
    const id = `b-${Date.now().toString(36)}`
    setState((prev) => ({ ...prev, billing: [{ ...row, id, created_at: new Date().toISOString() }, ...prev.billing] }))
    return id
  }, [])

  const updateBilling = useCallback((id: string, patch: Partial<BillingRow>) => {
    setState((prev) => ({ ...prev, billing: prev.billing.map((b) => (b.id === id ? { ...b, ...patch } : b)) }))
  }, [])

  const activateSubscription = useCallback((tier: SubscriptionTier) => {
    const end = new Date()
    end.setDate(end.getDate() + 30)
    setState((prev) => ({ ...prev, quota: buildQuota(tier, 100, { periodEnd: end.toISOString() }) }))
  }, [])

  const resetDemo = useCallback(() => {
    setState(seedPersisted())
    setThemeState('light')
  }, [])

  const value = useMemo<AppValue>(
    () => ({
      ...state,
      isGuest: !state.user,
      theme,
      setTheme,
      toggleTheme,
      login,
      logout,
      mergeNotice,
      dismissMergeNotice: () => setMergeNotice(false),
      quotaDialog,
      dismissQuotaDialog: () => setQuotaDialog(null),
      consumeQuota,
      createSession,
      appendMessage,
      updateMessage,
      renameSession,
      deleteSession,
      saveEvaluation,
      deleteEvaluation,
      retryEvaluation,
      setEvaluationStatus,
      clearMemory,
      addBilling,
      updateBilling,
      activateSubscription,
      resetDemo,
    }),
    [
      state, theme, setTheme, toggleTheme, login, logout, mergeNotice, quotaDialog, consumeQuota,
      createSession, appendMessage, updateMessage, renameSession, deleteSession, saveEvaluation, deleteEvaluation, retryEvaluation, setEvaluationStatus,
      clearMemory, addBilling, updateBilling, activateSubscription, resetDemo,
    ],
  )

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>
}

export function useApp() {
  const value = useContext(AppContext)
  if (!value) throw new Error('useApp must be used inside AppProvider')
  return value
}
