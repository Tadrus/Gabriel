import { Field, FieldLabel } from '@ui-sdk/react/field'
import { HugeiconsIcon } from '@hugeicons/react'
import { CheckmarkCircle02Icon, Mail01Icon, Moon02Icon, Sun03Icon } from '@hugeicons/core-free-icons'
import { Link, useNavigate, useSearch } from '@tanstack/react-router'
import { useState, type ReactNode } from 'react'
import { GlassButton } from '@/components/liquid-glass'
import { GlassInput, GlassInputError } from '@/components/liquid-glass/glass-input'
import { Brand } from '@/components/AppShell'
import { LangMenu } from '@/components/LangMenu'
import { useT } from '@/i18n'
import { useApp } from '@/lib/app-context'

export function AuthFrame({ children }: { children: ReactNode }) {
  const { t } = useT()
  const { theme, toggleTheme } = useApp()
  return (
    <div className="relative flex min-h-dvh flex-col">
      <div className="app-bg" aria-hidden />
      <header className="flex items-center justify-between gap-3 px-4 py-4 sm:px-6">
        <Brand />
        <div className="flex items-center gap-2">
          <LangMenu />
          <GlassButton
            size="lg"
            icon={<HugeiconsIcon icon={theme === 'dark' ? Sun03Icon : Moon02Icon} />}
            aria-label={theme === 'dark' ? t('ui.theme.light') : t('ui.theme.dark')}
            className="!w-12 !px-0"
            onClick={toggleTheme}
          />
        </div>
      </header>
      <main className="flex flex-1 items-start justify-center px-4 py-6 sm:items-center sm:py-10">
        <div className="w-full max-w-[440px]">{children}</div>
      </main>
      <footer className="text-muted px-4 py-5 text-center text-xs leading-relaxed sm:px-6">{t('common.disclaimer')}</footer>
    </div>
  )
}

export function LoginPage() {
  const { t } = useT()
  const { login, isGuest } = useApp()
  const navigate = useNavigate()
  const search = useSearch({ strict: false }) as { next?: string }
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState(false)

  const next = typeof search.next === 'string' && search.next.startsWith('/app') ? search.next : '/app/chat'

  const finishLogin = () => {
    login()
    navigate({ to: next as '/app/chat' })
  }

  return (
    <AuthFrame>
      <section className="panel fade-up p-5 sm:p-7" aria-labelledby="login-title">
        <h1 id="login-title" className="h1">{t('auth.h1')}</h1>
        <p className="text-muted mt-2 max-w-[42ch] text-sm">{t('auth.sub')}</p>

        {sent ? (
          <div className="panel-soft mt-5 flex items-start gap-3 p-3.5" role="status">
            <HugeiconsIcon icon={CheckmarkCircle02Icon} className="mt-0.5 size-5 shrink-0" />
            <p className="text-sm">{t('auth.sent')}</p>
          </div>
        ) : null}

        <form
          className="mt-6 flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault()
            setSent(true)
          }}
        >
          <Field name="email" className="relative">
            <FieldLabel className="mb-2 block px-1 text-sm font-medium">{t('auth.email')}</FieldLabel>
            <GlassInput
              size="lg"
              type="email"
              required
              autoComplete="email"
              placeholder="nama@email.com"
              value={email}
              onValueChange={(value) => { setEmail(String(value)); setSent(false) }}
              clearLabel={t('common.close')}
              start={<HugeiconsIcon icon={Mail01Icon} />}
              className="w-full"
            />
            <div className="mt-2 flex flex-col gap-1">
              <GlassInputError match="valueMissing">{t('ui.required')}</GlassInputError>
              <GlassInputError match="typeMismatch">{t('ui.invalid.email')}</GlassInputError>
            </div>
          </Field>
          <GlassButton type="submit" size="lg" material="tinted" className="btn-primary-tint w-full">
            {t('auth.send')}
          </GlassButton>
        </form>

        <div className="my-5 flex items-center gap-3">
          <span className="empty-rule flex-1" />
          <span className="text-muted text-xs">{t('ui.or')}</span>
          <span className="empty-rule flex-1" />
        </div>

        <GlassButton
          size="lg"
          className="w-full"
          icon={
            <svg viewBox="0 0 18 18" className="size-[18px]" aria-hidden>
              <path fill="#4285F4" d="M17.64 9.2c0-.64-.06-1.25-.16-1.84H9v3.48h4.84a4.14 4.14 0 0 1-1.8 2.72v2.26h2.92c1.7-1.57 2.68-3.88 2.68-6.62z" />
              <path fill="#34A853" d="M9 18c2.43 0 4.47-.8 5.96-2.18l-2.92-2.26c-.8.54-1.84.86-3.04.86-2.34 0-4.32-1.58-5.03-3.7H.96v2.33A9 9 0 0 0 9 18z" />
              <path fill="#FBBC05" d="M3.97 10.72a5.4 5.4 0 0 1 0-3.44V4.95H.96a9 9 0 0 0 0 8.1l3.01-2.33z" />
              <path fill="#EA4335" d="M9 3.58c1.32 0 2.5.45 3.44 1.35l2.58-2.58C13.46.89 11.43 0 9 0A9 9 0 0 0 .96 4.95l3.01 2.33C4.68 5.16 6.66 3.58 9 3.58z" />
            </svg>
          }
          iconPosition="start"
          onClick={finishLogin}
        >
          {t('auth.google')}
        </GlassButton>

        {!isGuest ? (
          <p className="text-muted mt-4 text-center text-xs">
            <Link to="/app/chat" className="link-underline">{t('nav.chat')}</Link>
          </p>
        ) : null}
      </section>
    </AuthFrame>
  )
}
