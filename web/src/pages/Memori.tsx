import { HugeiconsIcon } from '@hugeicons/react'
import { AiBrain01Icon, Delete02Icon } from '@hugeicons/core-free-icons'
import { useNavigate } from '@tanstack/react-router'
import { useState } from 'react'
import { GlassButton } from '@/components/liquid-glass'
import { ConfirmDialog, LockedDialog, Panel, QuotaBar } from '@/components/ui'
import { useT } from '@/i18n'
import { useApp } from '@/lib/app-context'

export function MemoriPage() {
  const { t, n } = useT()
  const { isGuest, memory, clearMemory } = useApp()
  const navigate = useNavigate()
  const [confirmOpen, setConfirmOpen] = useState(false)

  if (isGuest) {
    return (
      <LockedDialog
        title={t('anon.memory.blocked')}
        body={t('anon.login.required')}
        ctaLabel={t('anon.banner.cta')}
        backLabel={t('muh.locked.back')}
        onCta={() => navigate({ to: '/login', search: { next: '/app/memori' } })}
        onBack={() => navigate({ to: '/app/chat' })}
        icon={<HugeiconsIcon icon={AiBrain01Icon} />}
      />
    )
  }

  const empty = !memory.user.content.trim() && !memory.notes.content.trim()

  return (
    <div className="scroll-thin h-full overflow-x-hidden overflow-y-auto">
      <div className="mx-auto w-full max-w-[1000px] px-4 py-5 sm:px-6 sm:py-7">
        <p className="text-muted max-w-[58ch] text-sm">{t('mem.sub')}</p>

        {empty ? (
          <Panel className="mt-5 px-4 py-10 text-center">
            <p className="text-muted text-sm">{t('mem.empty')}</p>
          </Panel>
        ) : (
          <div className="mt-5 grid grid-cols-1 gap-3 md:grid-cols-2">
            <Panel className="flex flex-col p-4 sm:p-5">
              <h2 className="h3">{t('mem.user')}</h2>
              <p className="mt-3 flex-1 whitespace-pre-line text-sm leading-relaxed">{memory.user.content || t('mem.empty')}</p>
              <div className="mt-5">
                <QuotaBar label={t('mem.budget', { used: n(memory.user.used), limit: n(memory.user.limit) })} pct={(memory.user.used / memory.user.limit) * 100} />
              </div>
            </Panel>
            <Panel className="flex flex-col p-4 sm:p-5">
              <h2 className="h3">{t('mem.notes')}</h2>
              <p className="mt-3 flex-1 whitespace-pre-line text-sm leading-relaxed">{memory.notes.content || t('mem.empty')}</p>
              <div className="mt-5">
                <QuotaBar label={t('mem.budget', { used: n(memory.notes.used), limit: n(memory.notes.limit) })} pct={(memory.notes.used / memory.notes.limit) * 100} />
              </div>
            </Panel>
          </div>
        )}

        {!empty ? (
          <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
            <p className="text-muted text-xs">{t('mem.readonly')}</p>
            <GlassButton size="lg" icon={<HugeiconsIcon icon={Delete02Icon} />} iconPosition="start" onClick={() => setConfirmOpen(true)}>
              {t('mem.clear')}
            </GlassButton>
          </div>
        ) : null}
      </div>

      <ConfirmDialog
        open={confirmOpen}
        title={t('mem.clear.confirm')}
        confirmLabel={t('mem.clear')}
        cancelLabel={t('common.cancel')}
        onCancel={() => setConfirmOpen(false)}
        onConfirm={() => { clearMemory(); setConfirmOpen(false) }}
      />
    </div>
  )
}
