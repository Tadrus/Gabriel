import { HugeiconsIcon } from '@hugeicons/react'
import {
  Add01Icon as PlusIcon,
  AiBrain01Icon,
  BookOpen01Icon,
  Cancel01Icon,
  CreditCardIcon,
  Delete02Icon,
  Globe02Icon,
  Logout05Icon,
  Menu01Icon,
  Message01Icon,
  Moon02Icon,
  MoreHorizontalIcon,
  Notebook01Icon,
  PencilEdit01Icon,
  Search01Icon,
  Sun03Icon,
  UserCircleIcon,
} from '@hugeicons/core-free-icons'
import { Link, Outlet, useLocation, useNavigate } from '@tanstack/react-router'
import { useEffect, useMemo, useState } from 'react'
import { GlassButton } from '@/components/liquid-glass'
import { GlassButtonGroup, GlassButtonGroupItem } from '@/components/liquid-glass'
import { GlassDialog, GlassDialogClose, GlassDialogContent, GlassDialogFooter, GlassDialogTitle } from '@/components/liquid-glass/glass-dialog'
import { GlassDropdownMenu, GlassDropdownMenuContent, GlassDropdownMenuItem, GlassDropdownMenuSeparator, GlassDropdownMenuTrigger } from '@/components/liquid-glass/glass-dropdown-menu'
import { GlassInput } from '@/components/liquid-glass/glass-input'
import { GlassToaster } from '@/components/liquid-glass/glass-toast'
import { ConfirmDialog, MergeNotice, QuotaDialog, QuotaPopover } from '@/components/ui'
import { LOCALE_LABELS, useT, type Locale } from '@/i18n'
import { locales } from '@/i18n/strings'
import { useApp } from '@/lib/app-context'
import logoDark from '@/assets/logo-dark.png'
import logoLight from '@/assets/logo-light.png'

const NAV = [
  { to: '/app/chat', key: 'nav.chat', icon: Message01Icon },
  { to: '/app/muhasabah', key: 'nav.muhasabah', icon: Notebook01Icon },
  { to: '/app/rujukan', key: 'nav.rujukan', icon: BookOpen01Icon },
  { to: '/app/memori', key: 'nav.memori', icon: AiBrain01Icon },
  { to: '/app/langganan', key: 'nav.langganan', icon: CreditCardIcon },
] as const

function titleKey(pathname: string) {
  if (pathname.startsWith('/app/chat')) return 'nav.chat'
  if (pathname.startsWith('/app/muhasabah')) return 'muh.h1'
  if (pathname.startsWith('/app/rujukan')) return 'ruj.h1'
  if (pathname.startsWith('/app/sumber')) return 'ruj.source.title'
  if (pathname.startsWith('/app/memori')) return 'mem.h1'
  if (pathname.startsWith('/app/langganan')) return 'bill.h1'
  return 'app.title'
}

function shortTitleKey(pathname: string) {
  if (pathname.startsWith('/app/langganan')) return 'nav.langganan'
  return titleKey(pathname)
}

export function Brand() {
  return (
    <Link to="/app/chat" className="inline-flex min-h-11 items-center rounded-lg" aria-label="Gabriel">
      <img src={logoLight} alt="Gabriel" className="h-11 w-auto dark:hidden" />
      <img src={logoDark} alt="Gabriel" className="logo-dark-rim hidden h-11 w-auto dark:block" />
    </Link>
  )
}

export function AppShell() {
  const { t, locale, setLocale, n, date } = useT()
  const { user, isGuest, logout, theme, toggleTheme, sessions, createSession, renameSession, deleteSession, quota } = useApp()
  const navigate = useNavigate()
  const location = useLocation()
  const pathname = location.pathname
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [renameTarget, setRenameTarget] = useState<{ id: string; title: string } | null>(null)
  const [renameValue, setRenameValue] = useState('')
  const [deleteTarget, setDeleteTarget] = useState<{ id: string; title: string } | null>(null)

  const isChat = pathname.startsWith('/app/chat')
  const filtered = useMemo(() => sessions.filter((s) => s.title.toLowerCase().includes(query.trim().toLowerCase())), [sessions, query])

  useEffect(() => {
    setDrawerOpen(false)
  }, [pathname])

  useEffect(() => {
    if (!drawerOpen) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setDrawerOpen(false) }
    window.addEventListener('keydown', onKey)
    return () => { document.body.style.overflow = prev; window.removeEventListener('keydown', onKey) }
  }, [drawerOpen])

  const startNew = () => {
    const empty = sessions.find((s) => s.messages.length === 0)
    const id = empty?.id ?? createSession(t('chat.new'))
    setDrawerOpen(false)
    navigate({ to: '/app/chat/$sessionId', params: { sessionId: id } })
  }

  const sidebarContent = (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center justify-between gap-3 px-4 pb-4 pt-5">
        <Brand />
        <GlassButton size="md" icon={<HugeiconsIcon icon={Cancel01Icon} />} aria-label={t('common.close')} className="!w-10 !px-0 lg:hidden" onClick={() => setDrawerOpen(false)} />
      </div>

      <nav className="flex flex-col gap-1 px-3" aria-label={t('app.title')}>
        {NAV.map(({ to, key, icon }) => {
          const active = pathname === to || (to !== '/app/chat' && pathname.startsWith(to)) || (to === '/app/chat' && pathname.startsWith('/app/chat'))
          return (
            <Link
              key={to}
              to={to}
              onClick={() => setDrawerOpen(false)}
              aria-current={active ? 'page' : undefined}
              className={`flex min-h-11 items-center gap-3 rounded-lg px-3 text-sm font-medium transition-colors ${
                active ? 'bg-[var(--gb-surface-soft)] text-[var(--gb-fg)]' : 'text-[var(--gb-muted-aura)] hover:bg-[var(--gb-surface-soft)] hover:text-[var(--gb-fg)]'
              }`}
            >
              <HugeiconsIcon icon={icon} className="size-[18px] shrink-0" />
              <span className="truncate">{t(key)}</span>
            </Link>
          )
        })}
      </nav>

      {isChat ? (
        <div className="mt-5 flex min-h-0 flex-1 flex-col border-t px-3 pt-4" style={{ borderColor: 'var(--gb-border)' }}>
          <div className="flex flex-col gap-3 px-1">
            <GlassButton size="lg" material="tinted" className="btn-primary-tint w-full" icon={<HugeiconsIcon icon={PlusIcon} />} iconPosition="start" onClick={startNew}>
              {t('chat.new')}
            </GlassButton>
            <GlassInput
              size="md"
              value={query}
              onValueChange={setQuery}
              placeholder={t('chat.search')}
              aria-label={t('chat.search')}
              clearLabel={t('common.close')}
              start={<HugeiconsIcon icon={Search01Icon} />}
              material="tinted"
              className="w-full bg-[var(--gb-surface-soft)]"
            />
          </div>
          <div className="scroll-thin mt-3 min-h-0 flex-1 overflow-x-hidden overflow-y-auto pb-4" aria-label={t('ui.session.list')}>
            {filtered.length === 0 ? (
              <p className="text-muted px-2 py-4 text-xs">{sessions.length === 0 ? t('ui.empty.sessions') : t('ui.no.results')}</p>
            ) : (
              <ul className="flex flex-col gap-1">
                {filtered.map((s) => {
                  const active = pathname === `/app/chat/${s.id}`
                  return (
                    <li key={s.id}>
                      <div className={`flex items-center gap-1 rounded-lg ${active ? 'bg-[var(--gb-surface-soft)]' : 'hover:bg-[var(--gb-surface-soft)]'}`}>
                        <Link
                          to="/app/chat/$sessionId"
                          params={{ sessionId: s.id }}
                          onClick={() => setDrawerOpen(false)}
                          className="min-h-11 min-w-0 flex-1 rounded-lg px-3 py-2"
                        >
                          <span className="block truncate text-[13px] font-medium">{s.title}</span>
                          <span className="text-muted mono mt-0.5 block text-[11px]">{date(s.updated_at, { day: 'numeric', month: 'short' })} · {s.message_count} {t('nav.chat').toLowerCase()}</span>
                        </Link>
                        <GlassDropdownMenu over="center">
                          <GlassButtonGroup aria-label={t('ui.session.actions')} size="sm" material="clear" className="me-1">
                            <GlassDropdownMenuTrigger asChild>
                              <GlassButtonGroupItem aria-label={t('ui.session.actions')}>
                                <HugeiconsIcon icon={MoreHorizontalIcon} />
                              </GlassButtonGroupItem>
                            </GlassDropdownMenuTrigger>
                          </GlassButtonGroup>
                          <GlassDropdownMenuContent>
                            <GlassDropdownMenuItem onSelect={() => { setRenameTarget({ id: s.id, title: s.title }); setRenameValue(s.title) }}>
                              <HugeiconsIcon icon={PencilEdit01Icon} />
                              {t('chat.rename')}
                            </GlassDropdownMenuItem>
                            <GlassDropdownMenuSeparator />
                            <GlassDropdownMenuItem onSelect={() => setDeleteTarget({ id: s.id, title: s.title })}>
                              <HugeiconsIcon icon={Delete02Icon} />
                              {t('chat.delete')}
                            </GlassDropdownMenuItem>
                          </GlassDropdownMenuContent>
                        </GlassDropdownMenu>
                      </div>
                    </li>
                  )
                })}
              </ul>
            )}
          </div>
        </div>
      ) : (
        <div className="flex-1" />
      )}

      <div className="border-t px-4 py-4" style={{ borderColor: 'var(--gb-border)' }}>
        {isGuest ? (
          <div>
            <p className="eyebrow">{t('anon.quota')}</p>
            <GlassButton asChild size="md" material="tinted" className="btn-primary-tint mt-2.5 w-full">
              <Link to="/login" search={{ next: pathname }} onClick={() => setDrawerOpen(false)}>{t('anon.banner.cta')}</Link>
            </GlassButton>
          </div>
        ) : (
          <div className="flex items-center gap-3">
            <span className="panel-soft flex size-9 shrink-0 items-center justify-center rounded-full">
              <HugeiconsIcon icon={UserCircleIcon} className="size-5" />
            </span>
            <div className="min-w-0">
              <p className="truncate text-sm font-medium">{user?.name}</p>
              <p className="text-muted truncate text-xs">{user?.email}</p>
            </div>
          </div>
        )}
      </div>
    </div>
  )

  const themeLabel = theme === 'dark' ? t('ui.theme.light') : t('ui.theme.dark')

  return (
    <div className="flex h-dvh overflow-hidden">
      <div className="app-bg" aria-hidden />
      <aside className="sidebar fixed inset-y-0 start-0 z-30 hidden w-[272px] lg:block">{sidebarContent}</aside>

      {drawerOpen ? (
        <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label={t('ui.menu')}>
          <button type="button" className="drawer-overlay absolute inset-0" aria-label={t('common.close')} onClick={() => setDrawerOpen(false)} />
          <aside className="sidebar sidebar--solid drawer-panel relative flex h-full w-full flex-col shadow-xl sm:max-w-[340px]">{sidebarContent}</aside>
        </div>
      ) : null}

      <div className="flex h-dvh min-h-0 min-w-0 flex-1 flex-col lg:ms-[272px]">
        <header className="topbar sticky top-0 z-20 flex h-16 shrink-0 items-center gap-2 px-3 sm:gap-3 sm:px-5">
          <div className="lg:hidden">
            <GlassButton size="lg" icon={<HugeiconsIcon icon={Menu01Icon} />} aria-label={t('ui.menu')} className="!w-12 shrink-0 !px-0" onClick={() => setDrawerOpen(true)} />
          </div>
          <h1 className="min-w-0 flex-1 truncate text-[17px] font-semibold leading-tight tracking-[-0.015em] sm:text-xl">
            <span className="sm:hidden">{t(shortTitleKey(pathname))}</span>
            <span className="hidden sm:inline">{t(titleKey(pathname))}</span>
          </h1>
          <div className="flex shrink-0 items-center gap-2">
            <QuotaPopover />
            <div className="hidden sm:block">
              {/* No `over`: centred mode pins the list on its trigger and turns off flip-y, which clips it above the viewport at the topbar. */}
              <GlassDropdownMenu>
                <GlassButtonGroup aria-label={t('ui.language')} size="lg" material="tinted" className="bg-[var(--gb-surface)] text-[var(--gb-fg)]">
                  <GlassDropdownMenuTrigger asChild>
                    <GlassButtonGroupItem aria-label={t('ui.language')}>
                      <HugeiconsIcon icon={Globe02Icon} />
                    </GlassButtonGroupItem>
                  </GlassDropdownMenuTrigger>
                </GlassButtonGroup>
                <GlassDropdownMenuContent align="end">
                  {locales.map((l: Locale) => (
                    <GlassDropdownMenuItem key={l} onSelect={() => setLocale(l)}>
                      <span className="mono w-6 text-xs uppercase text-muted">{l}</span>
                      <span>{LOCALE_LABELS[l]}</span>
                      {locale === l ? <span className="ms-auto size-1.5 rounded-full bg-[var(--gb-accent)]" aria-hidden /> : null}
                    </GlassDropdownMenuItem>
                  ))}
                </GlassDropdownMenuContent>
              </GlassDropdownMenu>
            </div>
            <div className="hidden sm:block">
              <GlassButton size="lg" icon={<HugeiconsIcon icon={theme === 'dark' ? Sun03Icon : Moon02Icon} />} aria-label={themeLabel} className="!w-12 !px-0" onClick={toggleTheme} />
            </div>
            <GlassDropdownMenu>
              <GlassButtonGroup aria-label={t('ui.profile')} size="lg" material="tinted" className="bg-[var(--gb-surface)] text-[var(--gb-fg)]">
                <GlassDropdownMenuTrigger asChild>
                  <GlassButtonGroupItem aria-label={t('ui.profile')}>
                    <HugeiconsIcon icon={UserCircleIcon} />
                  </GlassButtonGroupItem>
                </GlassDropdownMenuTrigger>
              </GlassButtonGroup>
              <GlassDropdownMenuContent align="end">
                {user ? (
                  <>
                    <div className="px-3 py-2">
                      <p className="text-sm font-medium">{user.name}</p>
                      <p className="text-muted max-w-[16rem] truncate text-xs">{user.email}</p>
                    </div>
                    <GlassDropdownMenuSeparator />
                  </>
                ) : null}
                {isGuest ? (
                  <GlassDropdownMenuItem onSelect={() => navigate({ to: '/login', search: { next: pathname } })}>
                    <HugeiconsIcon icon={UserCircleIcon} />
                    {t('anon.banner.cta')}
                  </GlassDropdownMenuItem>
                ) : null}
                <GlassDropdownMenuItem onSelect={toggleTheme}>
                  <HugeiconsIcon icon={theme === 'dark' ? Sun03Icon : Moon02Icon} />
                  {themeLabel}
                </GlassDropdownMenuItem>
                {/* Below sm the header drops the globe button, so language lives here. */}
                <GlassDropdownMenuSeparator className="sm:hidden" />
                {locales.map((l: Locale) => (
                  <GlassDropdownMenuItem key={l} className="sm:hidden" onSelect={() => setLocale(l)}>
                    <span className="mono w-6 text-xs uppercase text-muted">{l}</span>
                    <span>{LOCALE_LABELS[l]}</span>
                    {locale === l ? <span className="ms-auto size-1.5 rounded-full bg-[var(--gb-accent)]" aria-hidden /> : null}
                  </GlassDropdownMenuItem>
                ))}
                {user ? (
                  <>
                    <GlassDropdownMenuSeparator />
                    <GlassDropdownMenuItem onSelect={() => { logout(); navigate({ to: '/login' }) }}>
                      <HugeiconsIcon icon={Logout05Icon} />
                      {t('nav.keluar')}
                    </GlassDropdownMenuItem>
                  </>
                ) : null}
              </GlassDropdownMenuContent>
            </GlassDropdownMenu>
          </div>
        </header>

        <main className="min-h-0 flex-1 overflow-hidden">
          <Outlet />
        </main>

        <footer className="text-muted shrink-0 border-t px-4 py-3 text-center text-xs leading-relaxed" style={{ borderColor: 'var(--gb-border)' }}>
          {t('common.disclaimer')}
        </footer>
      </div>

      <QuotaDialog />
      <MergeNotice />
      <GlassToaster side="bottom" align="end" />

      <GlassDialog open={Boolean(renameTarget)} onOpenChange={(next) => { if (!next) setRenameTarget(null) }}>
        <GlassDialogContent>
          <GlassDialogTitle>{t('chat.rename')}</GlassDialogTitle>
          <form
            method="dialog"
            className="flex flex-col gap-4"
            onSubmit={(event) => {
              event.preventDefault()
              const value = renameValue.trim()
              if (value && renameTarget) renameSession(renameTarget.id, value)
              setRenameTarget(null)
            }}
          >
            <GlassInput size="lg" value={renameValue} onValueChange={setRenameValue} aria-label={t('chat.rename')} clearLabel={t('common.close')} required autoFocus />
            <GlassDialogFooter>
              <GlassDialogClose>{t('common.cancel')}</GlassDialogClose>
              <GlassDialogClose type="submit" variant="solid" className="btn-primary-tint">{t('common.save')}</GlassDialogClose>
            </GlassDialogFooter>
          </form>
        </GlassDialogContent>
      </GlassDialog>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title={t('chat.delete.confirm')}
        description={deleteTarget?.title}
        confirmLabel={t('chat.delete')}
        cancelLabel={t('common.cancel')}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => {
          if (deleteTarget) {
            deleteSession(deleteTarget.id)
            if (pathname === `/app/chat/${deleteTarget.id}`) navigate({ to: '/app/chat' })
          }
          setDeleteTarget(null)
        }}
      />
    </div>
  )
}
