import { Link } from '@tanstack/react-router'
import { GlassButton } from '@/components/liquid-glass'
import { EmptyState } from '@/components/ui'
import { useT } from '@/i18n'
import { AuthFrame } from '@/pages/Login'

export function NotFoundPage() {
  const { t } = useT()
  return (
    <AuthFrame>
      <section className="panel p-5 text-center sm:p-7">
        <EmptyState
          title={t('common.error')}
          action={<GlassButton asChild size="lg" material="tinted" className="btn-primary-tint"><Link to="/app/chat">{t('ui.back.chat')}</Link></GlassButton>}
        />
      </section>
    </AuthFrame>
  )
}
