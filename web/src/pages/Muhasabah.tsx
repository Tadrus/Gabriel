import { HugeiconsIcon } from '@hugeicons/react'
import {
  Add01Icon,
  ArrowLeft01Icon,
  Delete02Icon,
  FileUploadIcon,
  Notebook01Icon,
  PencilEdit01Icon,
} from '@hugeicons/core-free-icons'
import { Link, useNavigate, useParams } from '@tanstack/react-router'
import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { GlassButton } from '@/components/liquid-glass'
import { GlassDialog, GlassDialogClose, GlassDialogContent, GlassDialogFooter, GlassDialogTitle } from '@/components/liquid-glass/glass-dialog'
import { GlassInput } from '@/components/liquid-glass/glass-input'
import { toast } from '@/components/liquid-glass/glass-toast'
import { ConfirmDialog, EmptyState, LockedDialog, Panel } from '@/components/ui'
import { useT } from '@/i18n'
import { useApp } from '@/lib/app-context'
import { EVAL_MAX_CHARS, ATTACH_MAX_BYTES } from '@/lib/pricing'
import type { Evaluation } from '@/lib/data'

function pad(n: number) { return String(n).padStart(2, '0') }
function todayIso() {
  const d = new Date()
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}
function kindForDate(iso: string): Evaluation['kind'] {
  const d = new Date(`${iso}T12:00:00`)
  const last = new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate()
  if (d.getMonth() === 11 && d.getDate() === 31) return 'tahunan'
  if (d.getDate() === last) return 'bulanan'
  if (d.getDay() === 0) return 'mingguan'
  return 'harian'
}

type EditorInitial = {
  id?: string
  eval_date: string
  title: string
  content: string
  created_via: Evaluation['created_via']
  transcribe?: boolean
}

export function EvalStatus({ evaluation, onRetry }: { evaluation: Evaluation; onRetry?: () => void }) {
  const { t, date } = useT()
  const status = evaluation.embed_status
  const label =
    status === 'pending'
      ? t('muh.status.pending')
      : status === 'deferred'
        ? t('muh.status.deferred', { time: date(evaluation.embed_after ?? new Date().toISOString(), { weekday: 'short', hour: '2-digit', minute: '2-digit', hour12: false }) })
        : status === 'embedded'
          ? t('muh.status.embedded')
          : t('muh.status.failed')
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
      <span className="status-dot" data-status={status} aria-hidden />
      <span className="text-muted text-xs">{label}</span>
      {status === 'failed' && onRetry ? (
        <button type="button" className="link-underline inline-flex min-h-11 items-center text-xs font-medium" onClick={onRetry}>
          {t('muh.status.retry')}
        </button>
      ) : null}
    </div>
  )
}

export function EvaluationEditor({ open, initial, onClose }: { open: boolean; initial: EditorInitial; onClose: () => void }) {
  const { t, n, locale } = useT()
  const { saveEvaluation, setEvaluationStatus, evaluations } = useApp()
  const [date, setDate] = useState(initial.eval_date)
  const [title, setTitle] = useState(initial.title)
  const [content, setContent] = useState(initial.content)
  const [replaceOpen, setReplaceOpen] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const maxDate = todayIso()

  useEffect(() => {
    if (!open) return
    setDate(initial.eval_date)
    setTitle(initial.title)
    setContent(initial.content)
    setError(null)
    setReplaceOpen(false)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, initial.id])

  const kind = kindForDate(date)

  const doSave = () => {
    const finalTitle = title.trim() || content.trim().split('\n')[0].slice(0, 60) || t('muh.h1')
    const id = saveEvaluation({
      id: initial.id,
      eval_date: date,
      kind,
      title: finalTitle,
      content: content.trim(),
      created_via: initial.transcribe ? 'foto' : initial.created_via,
      embed_status: 'pending',
    })
    toast.success(t('muh.saved'))
    onClose()
    window.setTimeout(() => setEvaluationStatus(id, 'embedded'), 1400)
  }

  const requestSave = (event?: FormEvent) => {
    event?.preventDefault()
    if (!content.trim()) {
      setError(t('ui.required'))
      return
    }
    if (content.length > EVAL_MAX_CHARS) {
      setError(t('muh.content.count', { n: n(EVAL_MAX_CHARS) }))
      return
    }
    const existing = evaluations.find((e) => e.eval_date === date && e.id !== initial.id)
    if (existing) {
      setReplaceOpen(true)
      return
    }
    doSave()
  }

  return (
    <>
      <GlassDialog open={open} onOpenChange={(next) => { if (!next) onClose() }}>
        <GlassDialogContent className="!w-[min(40rem,calc(100vw-2rem))]">
          <GlassDialogTitle>{initial.id ? t('common.edit') : t('muh.new')}</GlassDialogTitle>
          <form method="dialog" className="flex min-h-0 flex-1 flex-col gap-4" onSubmit={requestSave}>
            <div className="scroll-thin flex min-h-0 flex-1 flex-col gap-4 overflow-x-hidden overflow-y-auto pe-1">
              {initial.transcribe ? (
                <div className="panel-soft px-3 py-2.5 text-xs leading-relaxed">{t('muh.transcribe')}</div>
              ) : null}

              <div>
                <label htmlFor="muh-date" className="mb-2 block px-1 text-sm font-medium">{t('muh.date')}</label>
                <GlassInput
                  id="muh-date"
                  type="date"
                  size="lg"
                  lang={locale}
                  value={date}
                  onChange={(event) => setDate((event.target as HTMLInputElement).value)}
                  min="2020-01-01"
                  max={maxDate}
                  clearable={false}
                  className="w-full"
                />
                <p className="text-muted mt-2 px-1 text-xs">{t('muh.date.preview', { kind: t(`muh.kind.${kind}`) })}</p>
              </div>

              <div>
                <label htmlFor="muh-title" className="mb-2 block px-1 text-sm font-medium">{t('muh.title')}</label>
                <GlassInput id="muh-title" size="lg" value={title} onValueChange={(value) => setTitle(String(value))} clearLabel={t('common.close')} className="w-full" />
              </div>

              <div>
                <label htmlFor="muh-content" className="mb-2 block px-1 text-sm font-medium">{t('muh.content')}</label>
                <textarea
                  id="muh-content"
                  className="field-plain min-h-[11rem] resize-y"
                  value={content}
                  onChange={(event) => { setContent(event.target.value); setError(null) }}
                  maxLength={EVAL_MAX_CHARS}
                  aria-describedby="muh-count"
                  aria-invalid={Boolean(error)}
                />
                <p id="muh-count" className="text-muted mono mt-1.5 px-1 text-[11px]">
                  {t('muh.content.count', { n: n(content.length) })}
                </p>
                {error ? <p className="mt-1.5 px-1 text-xs" role="alert">{error}</p> : null}
              </div>
            </div>

            <GlassDialogFooter>
              <GlassDialogClose>{t('common.cancel')}</GlassDialogClose>
              <GlassDialogClose type="submit" variant="solid" className="btn-primary-tint">{t('muh.save')}</GlassDialogClose>
            </GlassDialogFooter>
          </form>
        </GlassDialogContent>
      </GlassDialog>

      <ConfirmDialog
        open={replaceOpen}
        title={t('muh.replace')}
        confirmLabel={t('muh.save')}
        cancelLabel={t('common.cancel')}
        onCancel={() => setReplaceOpen(false)}
        onConfirm={() => { setReplaceOpen(false); doSave() }}
      />
    </>
  )
}

export function MuhasabahPage() {
  const { t, date } = useT()
  const { isGuest, evaluations, retryEvaluation } = useApp()
  const navigate = useNavigate()
  const [editor, setEditor] = useState<{ open: boolean; initial: EditorInitial }>({
    open: false,
    initial: { eval_date: todayIso(), title: '', content: '', created_via: 'tulis' },
  })
  const [uploadError, setUploadError] = useState<string | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)

  const groups = useMemo(() => {
    const sorted = [...evaluations].sort((a, b) => b.eval_date.localeCompare(a.eval_date))
    const map = new Map<string, Evaluation[]>()
    for (const e of sorted) {
      const key = e.eval_date.slice(0, 7)
      const list = map.get(key) ?? []
      list.push(e)
      map.set(key, list)
    }
    return [...map.entries()]
  }, [evaluations])

  if (isGuest) {
    return (
      <LockedDialog
        title={t('muh.locked.title')}
        body={t('muh.locked.body')}
        ctaLabel={t('muh.locked.cta')}
        backLabel={t('muh.locked.back')}
        onCta={() => navigate({ to: '/login', search: { next: '/app/muhasabah' } })}
        onBack={() => navigate({ to: '/app/chat' })}
        icon={<HugeiconsIcon icon={Notebook01Icon} />}
      />
    )
  }

  const handleUpload = async (file: File | undefined) => {
    if (!file) return
    setUploadError(null)
    const allowed = ['txt', 'md', 'docx', 'pdf', 'jpg', 'jpeg', 'png', 'webp']
    const ext = file.name.split('.').pop()?.toLowerCase() ?? ''
    if (!allowed.includes(ext)) {
      setUploadError(t('ui.file.type'))
      return
    }
    if (file.size > ATTACH_MAX_BYTES) {
      setUploadError(t('ui.file.too.large'))
      return
    }
    const isImage = file.type.startsWith('image/') || ['jpg', 'jpeg', 'png', 'webp'].includes(ext)
    let content = ''
    if (ext === 'txt' || ext === 'md') {
      content = (await file.text()).slice(0, EVAL_MAX_CHARS)
    } else if (isImage) {
      content = 'Aku merasa lelah hari ini, tetapi aku bersyukur masih diberi kesempatan untuk memperbaiki diri. Aku sempat tergesa-gesa dan kurang menjaga niat. Besok aku ingin tidur lebih awal, memulai pekerjaan dengan niat yang jelas, dan tidak membawa rasa bersalah yang tidak perlu.'
    } else {
      content = 'Catatan yang diunggah dari dokumen. Aku ingin lebih jujur melihat batas kemampuanku, menjaga waktu istirahat, dan memulai hari dengan niat yang jelas. Aku bersyukur untuk hal-hal kecil yang hari ini berjalan baik.'
    }
    const today = todayIso()
    setEditor({
      open: true,
      initial: {
        eval_date: today,
        title: file.name.replace(/\.[^.]+$/, '').slice(0, 80),
        content,
        created_via: isImage ? 'foto' : 'unggah',
        transcribe: isImage,
      },
    })
    if (fileRef.current) fileRef.current.value = ''
  }

  return (
    <div className="scroll-thin h-full overflow-x-hidden overflow-y-auto">
      <div className="mx-auto w-full max-w-[1000px] px-4 py-5 sm:px-6 sm:py-7">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-muted max-w-[58ch] text-sm">{t('muh.upload.hint')}</p>
          </div>
          <div className="flex flex-col gap-2 sm:flex-row">
            <GlassButton
              size="lg"
              material="tinted"
              className="btn-primary-tint w-full sm:w-auto"
              icon={<HugeiconsIcon icon={Add01Icon} />}
              iconPosition="start"
              onClick={() => setEditor({ open: true, initial: { eval_date: todayIso(), title: '', content: '', created_via: 'tulis' } })}
            >
              {t('muh.new')}
            </GlassButton>
            <GlassButton
              size="lg"
              className="w-full sm:w-auto"
              icon={<HugeiconsIcon icon={FileUploadIcon} />}
              iconPosition="start"
              onClick={() => fileRef.current?.click()}
            >
              {t('muh.upload')}
            </GlassButton>
            <input
              ref={fileRef}
              type="file"
              className="sr-only"
              accept=".txt,.md,.docx,.pdf,.jpg,.jpeg,.png,.webp"
              aria-label={t('muh.upload')}
              onChange={(event) => void handleUpload(event.target.files?.[0])}
            />
          </div>
        </div>
        {uploadError ? <p className="mt-2 text-xs" role="alert">{uploadError}</p> : null}

        {evaluations.length === 0 ? (
          <Panel className="mt-6">
            <EmptyState title={t('muh.empty')} />
          </Panel>
        ) : (
          <div className="mt-6 flex flex-col gap-7">
            {groups.map(([month, items]) => (
              <section key={month} aria-label={date(`${month}-01`, { month: 'long', year: 'numeric' })}>
                <h2 className="h3 text-muted mb-3 capitalize">{date(`${month}-01`, { month: 'long', year: 'numeric' })}</h2>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {items.map((e) => (
                    <Panel key={e.id} className="flex flex-col gap-3 p-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="mono text-muted text-xs">{date(e.eval_date, { day: 'numeric', month: 'short', year: 'numeric' })}</span>
                        <span className="panel-soft rounded-full px-2.5 py-1 text-[11px]">{t(`muh.kind.${e.kind}`)}</span>
                      </div>
                      <div className="min-w-0">
                        <Link to="/app/muhasabah/$id" params={{ id: e.id }} className="h3 link-underline line-clamp-2">
                          {e.title}
                        </Link>
                        <p className="text-muted mt-1 line-clamp-2 text-sm leading-relaxed">{e.content}</p>
                      </div>
                      <div className="mt-auto flex flex-col gap-1.5">
                        <EvalStatus evaluation={e} onRetry={() => retryEvaluation(e.id)} />
                        {e.created_via === 'chat' ? <span className="text-muted text-[11px]">{t('muh.from_chat')}</span> : null}
                      </div>
                    </Panel>
                  ))}
                </div>
              </section>
            ))}
          </div>
        )}
      </div>

      <EvaluationEditor open={editor.open} initial={editor.initial} onClose={() => setEditor((prev) => ({ ...prev, open: false }))} />
    </div>
  )
}

export function MuhasabahDetailPage() {
  const { t, date } = useT()
  const { isGuest, evaluations, deleteEvaluation } = useApp()
  const params = useParams({ strict: false }) as { id?: string }
  const navigate = useNavigate()
  const evaluation = evaluations.find((e) => e.id === params.id)
  const [editorOpen, setEditorOpen] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)

  if (isGuest) {
    return (
      <LockedDialog
        title={t('muh.locked.title')}
        body={t('muh.locked.body')}
        ctaLabel={t('muh.locked.cta')}
        backLabel={t('muh.locked.back')}
        onCta={() => navigate({ to: '/login', search: { next: params.id ? `/app/muhasabah/${params.id}` : '/app/muhasabah' } })}
        onBack={() => navigate({ to: '/app/chat' })}
        icon={<HugeiconsIcon icon={Notebook01Icon} />}
      />
    )
  }

  if (!evaluation) {
    return (
      <div className="h-full overflow-y-auto p-4 sm:p-6">
        <EmptyState title={t('muh.empty')} action={<GlassButton asChild size="lg"><Link to="/app/muhasabah">{t('common.back')}</Link></GlassButton>} />
      </div>
    )
  }

  return (
    <div className="scroll-thin h-full overflow-x-hidden overflow-y-auto">
      <div className="mx-auto w-full max-w-[860px] px-4 py-5 sm:px-6 sm:py-7">
        <GlassButton asChild size="md" icon={<HugeiconsIcon icon={ArrowLeft01Icon} />} iconPosition="start">
          <Link to="/app/muhasabah">{t('common.back')}</Link>
        </GlassButton>

        <Panel className="mt-4 p-5 sm:p-7">
          <div className="flex flex-wrap items-center gap-2">
            <span className="panel-soft rounded-full px-2.5 py-1 text-[11px]">{t(`muh.kind.${evaluation.kind}`)}</span>
            <span className="mono text-muted text-xs">{date(evaluation.eval_date, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}</span>
            {evaluation.created_via === 'chat' ? <span className="text-muted text-[11px]">{t('muh.from_chat')}</span> : null}
          </div>
          <h2 className="h2 mt-3">{evaluation.title}</h2>
          <div className="mt-3">
            <EvalStatus evaluation={evaluation} />
          </div>
          <p className="mt-5 max-w-[68ch] whitespace-pre-line text-[15px] leading-relaxed">{evaluation.content}</p>
          <div className="mt-6 flex flex-wrap gap-2">
            <GlassButton size="lg" icon={<HugeiconsIcon icon={PencilEdit01Icon} />} iconPosition="start" onClick={() => setEditorOpen(true)}>
              {t('common.edit')}
            </GlassButton>
            <GlassButton size="lg" icon={<HugeiconsIcon icon={Delete02Icon} />} iconPosition="start" onClick={() => setDeleteOpen(true)}>
              {t('common.delete')}
            </GlassButton>
          </div>
        </Panel>
      </div>

      <EvaluationEditor
        open={editorOpen}
        initial={{
          id: evaluation.id,
          eval_date: evaluation.eval_date,
          title: evaluation.title,
          content: evaluation.content,
          created_via: evaluation.created_via,
        }}
        onClose={() => setEditorOpen(false)}
      />
      <ConfirmDialog
        open={deleteOpen}
        title={t('muh.delete.confirm')}
        description={evaluation.title}
        confirmLabel={t('common.delete')}
        cancelLabel={t('common.cancel')}
        onCancel={() => setDeleteOpen(false)}
        onConfirm={() => { deleteEvaluation(evaluation.id); setDeleteOpen(false); navigate({ to: '/app/muhasabah' }) }}
      />
    </div>
  )
}
