import { HugeiconsIcon } from '@hugeicons/react'
import { Alert01Icon, CheckmarkCircle02Icon } from '@hugeicons/core-free-icons'
import { Link, useNavigate, useSearch } from '@tanstack/react-router'
import { useEffect, useState } from 'react'
import { GlassButton } from '@/components/liquid-glass'
import { AuthFrame } from '@/pages/Login'
import { useT } from '@/i18n'
import { useApp } from '@/lib/app-context'

export function VerifyPage() {
  const { t } = useT()
  const { login } = useApp()
  const navigate = useNavigate()
  const search = useSearch({ strict: false }) as { token?: string }
  const token = typeof search.token === 'string' ? search.token : ''
  const [state, setState] = useState<'verifying' | 'invalid' | 'success'>('verifying')

  useEffect(() => {
    if (token !== 'demo') {
      const fail = window.setTimeout(() => setState('invalid'), 700)
      return () => window.clearTimeout(fail)
    }
    const done = window.setTimeout(() => {
      setState('success')
      login()
      navigate({ to: '/app/chat' })
    }, 900)
    return () => window.clearTimeout(done)
  }, [token, login, navigate])

  return (
    <AuthFrame>
      <section className="panel fade-up p-5 text-center sm:p-7" aria-labelledby="verify-title">
        <div className="panel-soft mx-auto flex size-12 items-center justify-center rounded-full">
          {state === 'invalid' ? (
            <HugeiconsIcon icon={Alert01Icon} className="size-6" />
          ) : state === 'success' ? (
            <HugeiconsIcon icon={CheckmarkCircle02Icon} className="size-6" />
          ) : (
            <span className="size-5 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden />
          )}
        </div>
        <h1 id="verify-title" className="h1 mt-4">{state === 'verifying' ? t('auth.verify.title') : t('auth.h1')}</h1>
        <p className="text-muted mt-2 text-sm" role="status" aria-live="polite">
          {state === 'invalid' ? t('auth.invalid') : state === 'success' ? t('auth.sent') : t('auth.verifying')}
        </p>
        {state === 'invalid' ? (
          <GlassButton asChild size="lg" material="tinted" className="btn-primary-tint mt-6 w-full">
            <Link to="/login">{t('auth.send')}</Link>
          </GlassButton>
        ) : null}
        {state === 'verifying' ? <div className="skeleton mx-auto mt-6 h-1.5 w-40" aria-hidden /> : null}
      </section>
    </AuthFrame>
  )
}
