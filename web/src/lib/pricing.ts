// Daily allowance = 50% of the effective weekly limit (base + rollover); the server derives it.
// Help-text rupiah: anon 37.5, free 375, basic 1500, plus 3750.
export const USD_IDR_RATE = 18500

export const PLANS = {
  anon: { price_idr: 0, weekly_idr: 75, monthly_idr: 300, rollover: false },
  free: { price_idr: 0, weekly_idr: 750, monthly_idr: 3000, rollover: false },
  basic: { price_idr: 25000, weekly_idr: 3000, monthly_idr: 10000, rollover: true, rollover_max_idr: 6000 },
  plus: { price_idr: 49000, weekly_idr: 7500, monthly_idr: 30000, rollover: true, rollover_max_idr: 15000 },
} as const

export type PlanId = keyof typeof PLANS
export type SubscriptionTier = 'basic' | 'plus'

export const DONATION_MIN_IDR = 1000
export const DONATION_MAX_IDR = 5000000
export const EVAL_MAX_CHARS = 60000
export const CHAT_ATTACH_MAX_IMAGES = 4
export const ATTACH_MAX_BYTES = 5 * 1024 * 1024
export const KITAB_COUNT = 15
