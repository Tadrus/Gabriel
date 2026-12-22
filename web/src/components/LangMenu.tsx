import { HugeiconsIcon } from '@hugeicons/react'
import { Globe02Icon } from '@hugeicons/core-free-icons'
import { GlassButtonGroup, GlassButtonGroupItem } from '@/components/liquid-glass'
import { GlassDropdownMenu, GlassDropdownMenuContent, GlassDropdownMenuItem, GlassDropdownMenuTrigger } from '@/components/liquid-glass/glass-dropdown-menu'
import { LOCALE_LABELS, useT, type Locale } from '@/i18n'
import { locales } from '@/i18n/strings'

export function LangMenu({ align = 'end' }: { align?: 'start' | 'center' | 'end' }) {
  const { t, locale, setLocale } = useT()
  return (
    <GlassDropdownMenu>
      <GlassButtonGroup aria-label={t('ui.language')} size="lg" material="tinted" className="bg-[var(--gb-surface)] text-[var(--gb-fg)]">
        <GlassDropdownMenuTrigger asChild>
          <GlassButtonGroupItem aria-label={t('ui.language')}>
            <HugeiconsIcon icon={Globe02Icon} />
          </GlassButtonGroupItem>
        </GlassDropdownMenuTrigger>
      </GlassButtonGroup>
      <GlassDropdownMenuContent align={align}>
        {locales.map((l: Locale) => (
          <GlassDropdownMenuItem key={l} onSelect={() => setLocale(l)}>
            <span className="mono text-muted w-6 text-xs uppercase">{l}</span>
            <span>{LOCALE_LABELS[l]}</span>
            {locale === l ? <span className="ms-auto size-1.5 rounded-full bg-[var(--gb-accent)]" aria-hidden /> : null}
          </GlassDropdownMenuItem>
        ))}
      </GlassDropdownMenuContent>
    </GlassDropdownMenu>
  )
}
