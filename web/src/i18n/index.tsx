import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { extra } from './extra'
import { locales, strings, type Locale } from './strings'

export type { Locale }

const COOKIE = 'gabriel_lang'
const YEAR = 60 * 60 * 24 * 365

function readCookie(name: string) {
  const hit = document.cookie.split('; ').find((row) => row.startsWith(`${name}=`))
  return hit ? decodeURIComponent(hit.split('=')[1]) : null
}

function initialLocale(): Locale {
  try {
    const fromUrl = new URLSearchParams(window.location.search).get('lang') ?? new URLSearchParams(window.location.hash.split('?')[1] ?? '').get('lang')
    const fromCookie = readCookie(COOKIE)
    const value = fromUrl ?? fromCookie ?? 'id'
    if ((locales as readonly string[]).includes(value)) return value as Locale
  } catch {
    /* noop */
  }
  return 'id'
}

type I18nValue = {
  locale: Locale
  dir: 'ltr' | 'rtl'
  setLocale: (locale: Locale) => void
  t: (key: string, vars?: Record<string, string | number>) => string
  n: (value: number) => string
  rupiah: (value: number) => string
  date: (value: string | Date, opts?: Intl.DateTimeFormatOptions) => string
  resetTime: (value: string | Date) => string
  time: (value: string | Date) => string
  intlLocale: string
}

const I18nContext = createContext<I18nValue | null>(null)

export function I18nProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>(initialLocale)
  const dir = locale === 'ar' ? 'rtl' : 'ltr'
  const intlLocale = locale === 'ar' ? 'ar-u-nu-latn' : locale

  const setLocale = useCallback((next: Locale) => {
    setLocaleState(next)
    document.cookie = `${COOKIE}=${next}; Max-Age=${YEAR}; Path=/; SameSite=Lax`
  }, [])

  useEffect(() => {
    document.documentElement.lang = locale
    document.documentElement.dir = dir
  }, [locale, dir])

  const value = useMemo<I18nValue>(() => {
    const dict: Record<string, string> = { ...strings[locale], ...extra[locale] }
    const fallback: Record<string, string> = { ...strings.id, ...extra.id }
    const t = (key: string, vars?: Record<string, string | number>) => {
      let text = dict[key] ?? fallback[key] ?? key
      if (vars) for (const [name, val] of Object.entries(vars)) text = text.replaceAll(`{${name}}`, String(val))
      return text
    }
    const nf = new Intl.NumberFormat(intlLocale)
    const date = (value: string | Date, opts?: Intl.DateTimeFormatOptions) =>
      new Intl.DateTimeFormat(intlLocale, opts ?? { day: 'numeric', month: 'long', year: 'numeric' }).format(new Date(value))
    const time = (value: string | Date) => new Intl.DateTimeFormat(intlLocale, { hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(value))
    const weekdaySep = locale === 'zh' ? ' ' : locale === 'ar' ? '، ' : ', '
    return {
      locale,
      dir,
      setLocale,
      t,
      n: (value: number) => nf.format(value),
      rupiah: (value: number) => `Rp${nf.format(value)}`,
      date,
      // "Senin, 00.00 WIB": the weekly reset lands on Monday 00:00 WIB.
      resetTime: (value) => `${date(value, { weekday: 'long' })}${weekdaySep}${time(value)} WIB`,
      time,
      intlLocale,
    }
  }, [locale, dir, intlLocale, setLocale])

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
}

export function useT() {
  const value = useContext(I18nContext)
  if (!value) throw new Error('useT must be used inside I18nProvider')
  return value
}

export const LOCALE_LABELS: Record<Locale, string> = { id: 'Bahasa Indonesia', en: 'English', zh: '中文', ar: 'العربية' }
