import { HugeiconsIcon } from '@hugeicons/react'
import {
  Alert01Icon,
  ArrowRight01Icon,
  ArrowUp02Icon,
  Attachment01Icon,
  BookOpen01Icon,
  Cancel01Icon,
  CheckmarkCircle02Icon,
  ChevronDownIcon,
  File01Icon,
  Image01Icon,
  Search01Icon,
} from '@hugeicons/core-free-icons'
import { Link, useNavigate, useParams } from '@tanstack/react-router'
import { useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { GlassButton } from '@/components/liquid-glass'
import { EmptyState } from '@/components/ui'
import { useT } from '@/i18n'
import { useApp } from '@/lib/app-context'
import { ATTACH_MAX_BYTES, CHAT_ATTACH_MAX_IMAGES } from '@/lib/pricing'
import { SOURCE_BY_ID, type Citation, type Message, type Session, type TraceStep } from '@/lib/data'
import markDark from '@/assets/mark-dark.png'
import markLight from '@/assets/mark-light.png'

const sleep = (ms: number) => new Promise((resolve) => window.setTimeout(resolve, ms))

function makeCitation(sourceId: string, n: number): Citation {
  const s = SOURCE_BY_ID[sourceId]
  return { n, source_id: s.source_id, kitab: s.kitab, ref: s.ref, arab: s.arab, terjemahan: s.terjemahan.id }
}

function buildReply(text: string, locale: string): { citations: Citation[]; content: string; trace: TraceStep[] } {
  const lower = text.toLowerCase()
  if (lower.includes('niat')) {
    const citations = [makeCitation('bukhari-niat-1', 1), makeCitation('quran-al-hasyr-18', 2)]
    return {
      citations,
      content:
        'Mulailah dengan satu kalimat niat yang jelas: pekerjaan ini kamu lakukan untuk mencari rezeki yang halal, menunaikan tanggung jawab, dan memberi manfaat. Nabi ﷺ mengingatkan bahwa nilai amal bergantung pada niatnya [[1]].\n\nBila hasil belum sesuai harapan, ingat bahwa usaha yang jujur tetap bernilai. Perhatikan juga apa yang kamu siapkan untuk hari esok [[2]].',
      trace: [
        { index: 1, kind: 'search', tool: 'rujukan.search', summary: 'Mencari di kitab', duration_ms: 390, detail: 'Kueri: niat, bekerja, rezeki', snippets: ['Sahih al-Bukhari no. 1', 'QS Al-Hasyr 59:18'] },
        { index: 2, kind: 'compose', tool: 'answer.compose', summary: 'Menyusun jawaban', duration_ms: 820 },
        { index: 3, kind: 'verify', tool: 'rujukan.verify', summary: 'Memeriksa rujukan', duration_ms: 180, ok: 2, total: 2 },
      ],
    }
  }
  if (lower.includes('sabar') || lower.includes('kecewa')) {
    const citations = [makeCitation('quran-al-baqarah-153', 1), makeCitation('muslim-sabar-1', 2), makeCitation('quran-asy-syarh-5', 3)]
    return {
      citations,
      content:
        'Kecewa itu wajar. Al-Qur\'an mengajak kita mencari pertolongan dengan sabar dan salat, bukan menyangkal rasa sakit [[1]]. Sabar bukan berarti berhenti berusaha, melainkan menjaga hati tetap dekat kepada Allah sambil melakukan langkah yang mampu kita lakukan.\n\nKeadaan seorang mukmin tidak pernah benar-benar merugi: saat lapang ia bersyukur, saat sempit ia bersabar [[2]]. Dan bersama kesulitan selalu ada kemudahan [[3]]. Coba tuliskan satu hal kecil yang masih bisa kamu perbaiki besok.',
      trace: [
        { index: 1, kind: 'search', tool: 'rujukan.search', summary: 'Mencari di kitab', duration_ms: 410, detail: 'Kueri: sabar, kecewa, usaha', snippets: ['QS Al-Baqarah 2:153', 'Sahih Muslim no. 2999', 'QS Al-Insyirah 94:5-6'] },
        { index: 2, kind: 'sessions', tool: 'sessions.search', summary: 'Melihat sesi lain', duration_ms: 120, detail: '1 sesi terkait ditemukan' },
        { index: 3, kind: 'compose', tool: 'answer.compose', summary: 'Menyusun jawaban', duration_ms: 780 },
        { index: 4, kind: 'verify', tool: 'rujukan.verify', summary: 'Memeriksa rujukan', duration_ms: 190, ok: 3, total: 3 },
      ],
    }
  }
  if (lower.includes('muhasabah') || lower.includes('evaluasi')) {
    const citations = [makeCitation('quran-al-hasyr-18', 1), makeCitation('bukhari-niat-1', 2)]
    return {
      citations,
      content:
        'Muhasabah bukan ajang menghakimi diri. Ia ruang untuk melihat dengan jujur apa yang sudah kita lakukan dan apa yang masih perlu diperbaiki [[1]]. Mulailah dari satu hari, satu peristiwa, satu niat [[2]].\n\nTuliskan apa yang kamu syukuri, apa yang kamu sesali, dan satu langkah kecil untuk besok. Setelah itu tutup catatan dan berdoa, tanpa terus mengulang rasa bersalah.',
      trace: [
        { index: 1, kind: 'search', tool: 'rujukan.search', summary: 'Mencari di kitab', duration_ms: 380, detail: 'Kueri: muhasabah, evaluasi diri', snippets: ['QS Al-Hasyr 59:18', 'Sahih al-Bukhari no. 1'] },
        { index: 2, kind: 'eval', tool: 'evaluations.list', summary: 'Membaca muhasabah', duration_ms: 160, detail: '3 catatan terakhir dibaca' },
        { index: 3, kind: 'compose', tool: 'answer.compose', summary: 'Menyusun jawaban', duration_ms: 800 },
        { index: 4, kind: 'verify', tool: 'rujukan.verify', summary: 'Memeriksa rujukan', duration_ms: 180, ok: 2, total: 2 },
      ],
    }
  }
  const citations = [makeCitation('quran-ar-rad-28', 1), makeCitation('quran-al-baqarah-286', 2), makeCitation('quran-asy-syarh-5', 3)]
  return {
    citations,
    content:
      'Terima kasih sudah bercerita. Apa yang kamu rasakan itu nyata, dan tidak semua beban harus kamu selesaikan sekaligus. Al-Qur\'an mengingatkan bahwa hati menjadi tenang dengan mengingat Allah [[1]], dan Allah tidak membebani seseorang melebihi kesanggupannya [[2]].\n\nCobalah ambil satu langkah kecil hari ini: berhenti sebentar, tarik napas, lalu lakukan satu hal yang paling mungkin kamu kerjakan. Bersama kesulitan selalu ada kemudahan [[3]]. Aku di sini untuk menemanimu berpikir, bukan menghakimi.',
    trace: [
      { index: 1, kind: 'search', tool: 'rujukan.search', summary: 'Mencari di kitab', duration_ms: 420, detail: `Kueri: ${text.slice(0, 70)}`, snippets: ["QS Ar-Ra'd 13:28", 'QS Al-Baqarah 2:286', 'QS Al-Insyirah 94:5-6'] },
      { index: 2, kind: 'eval', tool: 'evaluations.list', summary: 'Membaca muhasabah', duration_ms: 170, detail: '3 catatan terakhir dibaca' },
      { index: 3, kind: 'compose', tool: 'answer.compose', summary: 'Menyusun jawaban', duration_ms: 900 },
      { index: 4, kind: 'verify', tool: 'rujukan.verify', summary: 'Memeriksa rujukan', duration_ms: 210, ok: 3, total: 3 },
    ],
  }
}

function RichText({ content, citations, onCitation }: { content: string; citations?: Citation[]; onCitation: (c: Citation, all: Citation[]) => void }) {
  const { t } = useT()
  return (
    <>
      {content.split(/\n\n+/).map((para, pi) => (
        <p key={pi}>
          {para.split(/(\[\[\d+\]\])/g).map((part, i) => {
            const match = part.match(/^\[\[(\d+)\]\]$/)
            if (match) {
              const n = Number(match[1])
              const c = citations?.find((item) => item.n === n)
              if (!c) return <span key={i}>{part}</span>
              return (
                <button
                  key={i}
                  type="button"
                  className="citation-chip"
                  aria-label={`${t('ui.citation.open')} ${n}`}
                  onClick={() => onCitation(c, citations ?? [c])}
                >
                  {n}
                </button>
              )
            }
            return <span key={i} className="whitespace-pre-line">{part}</span>
          })}
        </p>
      ))}
    </>
  )
}

function ProcessPanel({ trace, citations }: { trace: TraceStep[]; citations: number }) {
  const { t } = useT()
  if (trace.length === 0) return null
  return (
    <details className="panel-soft group w-full">
      <summary className="flex cursor-pointer list-none flex-wrap items-center gap-x-2.5 gap-y-1 px-3 py-2.5 [&::-webkit-details-marker]:hidden">
        <HugeiconsIcon icon={Search01Icon} className="size-4 shrink-0" />
        <span className="text-xs font-medium">{t('chat.trace.title')}</span>
        <span className="text-muted text-xs">{t('chat.trace.summary', { steps: trace.length, citations })}</span>
        <HugeiconsIcon icon={ChevronDownIcon} className="ms-auto size-4 shrink-0 transition-transform group-open:rotate-180" />
      </summary>
      <div className="border-t px-3 py-3" style={{ borderColor: 'var(--gb-border)' }}>
        <ol className="flex flex-col gap-3" aria-label={t('ui.trace.steps')}>
          {trace.map((step) => (
            <li key={`${step.index}-${step.kind}`} className="flex gap-3">
              <span className="mono text-muted mt-0.5 flex size-[18px] shrink-0 items-center justify-center rounded-full border text-[10px]" style={{ borderColor: 'var(--gb-border)' }}>
                {step.index}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex items-baseline justify-between gap-3">
                  <span className="text-xs font-medium">{t(`chat.trace.${step.kind}`)}</span>
                  <span className="mono text-muted shrink-0 text-[10px]">{step.duration_ms} ms</span>
                </div>
                {step.kind === 'verify' && step.ok != null ? (
                  <p className="text-muted mt-0.5 flex items-center gap-1.5 text-[11px]">
                    <HugeiconsIcon icon={CheckmarkCircle02Icon} className="size-3.5 shrink-0" />
                    {t('chat.trace.verify.ok', { ok: step.ok, total: step.total ?? step.ok })}
                  </p>
                ) : null}
                {step.detail ? (
                  <details className="mt-1">
                    <summary className="text-muted cursor-pointer list-none text-[11px] underline decoration-current/30 underline-offset-2 [&::-webkit-details-marker]:hidden">
                      {step.tool ?? t('ui.detail')}
                    </summary>
                    <div className="mt-1.5 flex flex-col gap-1">
                      <p className="text-muted text-[11px]">{step.detail}</p>
                      {step.snippets?.slice(0, 3).map((snippet, index) => (
                        <p key={index} className="mono text-muted text-[10px] leading-relaxed">{snippet.slice(0, 160)}</p>
                      ))}
                    </div>
                  </details>
                ) : null}
              </div>
            </li>
          ))}
        </ol>
      </div>
    </details>
  )
}

function CitationRefs({ citations, onCitation }: { citations: Citation[]; onCitation: (c: Citation, all: Citation[]) => void }) {
  const { t } = useT()
  if (citations.length === 0) return null
  return (
    <div className="mt-1 flex flex-wrap items-center gap-2">
      {citations.map((c) => (
        <button
          key={c.n}
          type="button"
          className="panel-soft inline-flex min-h-11 items-center gap-2 rounded-full px-3 text-start text-xs transition-colors hover:bg-[var(--gb-tint)]"
          onClick={() => onCitation(c, citations)}
          aria-label={`${t('ui.citation.open')} ${c.ref}`}
        >
          <span className="mono flex size-5 shrink-0 items-center justify-center rounded-full border text-[10px]" style={{ borderColor: 'var(--gb-border)' }}>{c.n}</span>
          <span className="truncate">{c.ref}</span>
        </button>
      ))}
    </div>
  )
}

function CitationDrawer({
  active,
  all,
  onSelect,
  onClose,
  mobile,
}: {
  active: Citation
  all: Citation[]
  onSelect: (c: Citation) => void
  onClose: () => void
  mobile?: boolean
}) {
  const { t } = useT()
  const body = (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex shrink-0 items-center justify-between gap-3 border-b px-4 py-3" style={{ borderColor: 'var(--gb-border)' }}>
        <div className="min-w-0">
          <p className="eyebrow">{t('chat.citation.title')}</p>
          <p className="text-muted mono mt-0.5 text-xs">{active.ref}</p>
        </div>
        <GlassButton autoFocus size="md" icon={<HugeiconsIcon icon={Cancel01Icon} />} aria-label={t('ui.citation.close')} className="!w-10 shrink-0 !px-0" onClick={onClose} />
      </div>
      <div className="scroll-thin min-h-0 flex-1 overflow-x-hidden overflow-y-auto p-4">
        <div className="panel-soft p-4" style={{ borderInlineStartWidth: 3, borderInlineStartColor: 'var(--gb-cite)' }}>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-muted text-xs">{active.kitab}</span>
            <span className="text-muted" aria-hidden>·</span>
            <span className="text-xs font-medium">{active.ref}</span>
          </div>
          <p className="arabic mt-4" lang="ar" dir="rtl">{active.arab}</p>
          <p className="text-muted mt-3 text-sm leading-relaxed">{active.terjemahan}</p>
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <span className="panel-soft inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px]">
              <HugeiconsIcon icon={CheckmarkCircle02Icon} className="size-3.5" />
              {t('chat.citation.verified')}
            </span>
            <GlassButton asChild size="md" material="tinted" className="btn-primary-tint" icon={<HugeiconsIcon icon={BookOpen01Icon} />} iconPosition="start">
              <Link to="/app/sumber/$sourceId" params={{ sourceId: active.source_id }} onClick={onClose}>{t('chat.citation.open')}</Link>
            </GlassButton>
          </div>
        </div>

        {all.length > 1 ? (
          <div className="mt-5">
            <div className="flex flex-col gap-1.5">
              {all.map((c) => {
                const selected = c.n === active.n
                return (
                  <button
                    key={c.n}
                    type="button"
                    onClick={() => onSelect(c)}
                    className={`flex min-h-11 items-center gap-2.5 rounded-lg border px-3 py-2 text-start text-xs transition-colors ${
                      selected ? 'bg-[var(--gb-surface-soft)]' : 'hover:bg-[var(--gb-surface-soft)]'
                    }`}
                    style={{ borderColor: 'var(--gb-border)' }}
                  >
                    <span className="mono flex size-5 shrink-0 items-center justify-center rounded-full border text-[10px]" style={{ borderColor: 'var(--gb-border)' }}>{c.n}</span>
                    <span className="min-w-0 flex-1 truncate">{c.ref}</span>
                    {selected ? <span className="size-1.5 shrink-0 rounded-full bg-[var(--gb-accent)]" aria-hidden /> : null}
                  </button>
                )
              })}
            </div>
          </div>
        ) : null}
      </div>
    </div>
  )

  if (mobile) {
    return (
      <div className="fixed inset-0 z-50 md:hidden" role="dialog" aria-modal="true" aria-label={t('chat.citation.title')}>
        <button type="button" className="drawer-overlay absolute inset-0" aria-label={t('ui.citation.close')} onClick={onClose} />
        <aside className="sheet-panel panel-plain absolute inset-y-0 end-0 flex h-full w-full flex-col">{body}</aside>
      </div>
    )
  }
  return <aside className="panel-plain hidden h-full min-h-0 w-[360px] shrink-0 flex-col md:flex" aria-label={t('chat.citation.title')}>{body}</aside>
}

type Attachment = { id: string; name: string; size: number; type: string; isImage: boolean }

function Composer({ session, onSent, draft, onDraftChange }: { session: Session | null; onSent: () => void; draft: string; onDraftChange: (value: string) => void }) {
  const { t } = useT()
  const { consumeQuota, createSession, appendMessage, renameSession } = useApp()
  const navigate = useNavigate()
  const [files, setFiles] = useState<Attachment[]>([])
  const [fileError, setFileError] = useState<string | null>(null)
  const taRef = useRef<HTMLTextAreaElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const busy = Boolean(session?.messages.some((m) => m.streaming))

  useEffect(() => {
    const el = taRef.current
    if (!el) return
    el.style.height = 'auto'
    const next = Math.min(el.scrollHeight + 2, 160) // +2 for the 1px border on each side (border-box)
    el.style.height = `${next}px`
    el.style.overflowY = el.scrollHeight > 160 ? 'auto' : 'hidden'
  }, [draft])

  const addFiles = (incoming: FileList | null) => {
    if (!incoming) return
    setFileError(null)
    const allowed = ['txt', 'md', 'docx', 'pdf', 'jpg', 'jpeg', 'png', 'webp']
    const next = [...files]
    for (const file of Array.from(incoming)) {
      const ext = file.name.split('.').pop()?.toLowerCase() ?? ''
      if (!allowed.includes(ext)) {
        setFileError(t('ui.file.type'))
        continue
      }
      if (file.size > ATTACH_MAX_BYTES) {
        setFileError(t('ui.file.too.large'))
        continue
      }
      const isImage = file.type.startsWith('image/')
      const images = next.filter((f) => f.isImage).length
      const docs = next.filter((f) => !f.isImage).length
      if ((isImage && images >= CHAT_ATTACH_MAX_IMAGES) || (!isImage && docs >= 1)) {
        setFileError(t('ui.too.many.files'))
        continue
      }
      next.push({ id: `${file.name}-${file.size}-${Math.random()}`, name: file.name, size: file.size, type: file.type, isImage })
    }
    setFiles(next)
    if (inputRef.current) inputRef.current.value = ''
  }

  const send = (event?: FormEvent) => {
    event?.preventDefault()
    const text = draft.trim()
    if (busy || (!text && files.length === 0)) return
    // Mock cost: about Rp16 per 300 characters (free Rp3,000 ≈ 190 messages).
    const costUsd = Math.max(0.0003, (text.length + files.length * 240) * 0.000003)
    const error = consumeQuota(costUsd)
    if (error) return

    let sessionId = session?.id
    if (!sessionId) sessionId = createSession(text.slice(0, 48) || t('chat.new'))
    if (session && (session.title === t('chat.new') || session.title.trim() === '') && text) {
      renameSession(session.id, text.slice(0, 48))
    }

    appendMessage(sessionId, {
      id: `m-${Date.now().toString(36)}`,
      role: 'user',
      content: text,
      attachments: files.map((f) => f.name),
      created_at: new Date().toISOString(),
    })
    onDraftChange('')
    setFiles([])
    setFileError(null)
    onSent()

    if (!session) navigate({ to: '/app/chat/$sessionId', params: { sessionId } })
    void respond(sessionId, text)
  }

  const respond = async (sessionId: string, text: string) => {
    const assistantId = `m-${Date.now().toString(36)}-a`
    const lower = text.toLowerCase()

    if (lower.includes('tanpa rujukan') || lower.includes('no reference')) {
      await sleep(500)
      appendMessage(sessionId, {
        id: assistantId,
        role: 'system',
        content: t('chat.no_reference'),
        created_at: new Date().toISOString(),
      })
      return
    }

    if (text.length > 4000) {
      appendMessage(sessionId, { id: assistantId, role: 'assistant', content: '', error: t('chat.error.too_long'), created_at: new Date().toISOString() })
      return
    }
    if (lower.includes('terlalu cepat')) {
      appendMessage(sessionId, { id: assistantId, role: 'assistant', content: '', error: t('chat.error.too_fast'), created_at: new Date().toISOString() })
      return
    }
    if (lower.includes('gagal total')) {
      appendMessage(sessionId, { id: assistantId, role: 'assistant', content: '', error: t('chat.error.generic'), created_at: new Date().toISOString() })
      return
    }

    const reply = buildReply(text, 'id')
    appendMessage(sessionId, {
      id: assistantId,
      role: 'assistant',
      content: '',
      trace: [],
      streaming: true,
      created_at: new Date().toISOString(),
    })

    const trace: TraceStep[] = []
    for (const step of reply.trace) {
      if (step.kind === 'verify') continue
      await sleep(340)
      trace.push(step)
      update(sessionId, assistantId, { trace: [...trace] })
    }

    const words = reply.content.split(/(\s+)/)
    let streamed = ''
    for (let i = 0; i < words.length; i += 18) {
      streamed += words.slice(i, i + 18).join('')
      update(sessionId, assistantId, { content: streamed })
      await sleep(32)
    }
    const verify = reply.trace.find((step) => step.kind === 'verify')
    if (verify) {
      await sleep(260)
      trace.push(verify)
    }
    update(sessionId, assistantId, { content: reply.content, citations: reply.citations, trace: [...trace], streaming: false })
  }

  // Setter is stable from context; kept local so the async loop always sees the latest one.
  const { updateMessage } = useApp()
  const update = (sessionId: string, messageId: string, patch: Partial<Message>) => updateMessage(sessionId, messageId, patch)

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing && window.innerWidth >= 768) {
      event.preventDefault()
      send()
    }
  }

  return (
    <form className="composer-bar shrink-0 border-t px-3 pb-3 pt-3 sm:px-6 sm:pb-4" style={{ borderColor: 'var(--gb-border)' }} onSubmit={send}>
      {files.length > 0 ? (
        <div className="mx-auto mb-2 flex max-w-[820px] flex-wrap gap-2">
          {files.map((f) => (
            <span key={f.id} className="panel-soft inline-flex min-h-11 max-w-full items-center gap-2 rounded-full px-3 text-xs">
              <HugeiconsIcon icon={f.isImage ? Image01Icon : File01Icon} className="size-4 shrink-0" />
              <span className="max-w-[46vw] truncate">{f.name}</span>
              <button type="button" className="flex size-8 shrink-0 items-center justify-center rounded-full" aria-label={t('ui.remove')} onClick={() => setFiles((prev) => prev.filter((x) => x.id !== f.id))}>
                <HugeiconsIcon icon={Cancel01Icon} className="size-4" />
              </button>
            </span>
          ))}
        </div>
      ) : null}
      {fileError ? <p className="mx-auto mb-2 max-w-[820px] text-xs" role="alert">{fileError}</p> : null}
      <div className="mx-auto flex max-w-[820px] items-end gap-2">
        <input
          ref={inputRef}
          type="file"
          className="sr-only"
          multiple
          accept=".txt,.md,.docx,.pdf,.jpg,.jpeg,.png,.webp"
          onChange={(event) => addFiles(event.target.files)}
          aria-label={t('chat.attach')}
        />
        <GlassButton
          size="lg"
          icon={<HugeiconsIcon icon={Attachment01Icon} />}
          aria-label={t('chat.attach')}
          className="!w-12 shrink-0 !px-0"
          onClick={() => inputRef.current?.click()}
          disabled={busy}
        />
        <label className="sr-only" htmlFor="chat-composer">{t('chat.placeholder')}</label>
        <textarea
          id="chat-composer"
          ref={taRef}
          rows={1}
          value={draft}
          onChange={(event) => onDraftChange(event.target.value)}
          onKeyDown={onKeyDown}
          placeholder={t('chat.placeholder')}
          className="field-plain min-h-12 max-h-40 flex-1 resize-none py-3 placeholder:text-sm sm:placeholder:text-[15px]"
          disabled={busy}
        />
        <GlassButton
          type="submit"
          size="lg"
          material="tinted"
          aria-label={t('chat.send')}
          className="btn-primary-tint shrink-0 !w-12 !px-0 sm:!w-auto sm:!px-5"
          icon={<HugeiconsIcon icon={ArrowUp02Icon} />}
          disabled={busy || (!draft.trim() && files.length === 0)}
        >
          <span className="hidden sm:inline">{t('chat.send')}</span>
        </GlassButton>
      </div>
      <p className="text-muted mx-auto mt-2 hidden max-w-[820px] ps-14 text-xs sm:block">{t('chat.attach.hint')}</p>
    </form>
  )
}

export function ChatPage() {
  const { t } = useT()
  const { sessions, isGuest, theme } = useApp()
  const params = useParams({ strict: false }) as { sessionId?: string }
  const session = useMemo(() => sessions.find((s) => s.id === params.sessionId) ?? null, [sessions, params.sessionId])
  const scrollRef = useRef<HTMLDivElement>(null)
  const [active, setActive] = useState<{ c: Citation; all: Citation[] } | null>(null)
  const [draft, setDraft] = useState('')
  const starters = [t('ui.chat.starter.1'), t('ui.chat.starter.2'), t('ui.chat.starter.3')]

  const pickStarter = (text: string) => {
    setDraft(text)
    window.setTimeout(() => document.getElementById('chat-composer')?.focus(), 0)
  }

  useEffect(() => {
    const el = scrollRef.current
    // An empty session keeps the greeting in view; only real messages scroll to the end.
    if (el && session?.messages.length) el.scrollTop = el.scrollHeight
  }, [session?.messages.length, session?.messages.at(-1)?.content, active])

  useEffect(() => {
    if (!active) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const onKey = (e: globalThis.KeyboardEvent) => { if (e.key === 'Escape') setActive(null) }
    window.addEventListener('keydown', onKey)
    return () => { document.body.style.overflow = prev; window.removeEventListener('keydown', onKey) }
  }, [active])

  return (
    <div className="flex h-full min-h-0 flex-col">
      {isGuest ? (
        <div className="panel-soft mx-3 mt-3 flex shrink-0 flex-col items-stretch gap-2 px-3 py-2.5 sm:mx-6 sm:mt-4 sm:flex-row sm:items-center sm:gap-x-3">
          <p className="min-w-0 flex-1 text-xs leading-relaxed">{t('anon.banner')}</p>
          <Link to="/login" search={{ next: '/app/chat' }} className="link-underline hidden min-h-11 shrink-0 items-center text-sm font-medium lg:inline-flex">
            {t('anon.banner.cta')}
          </Link>
          <GlassButton asChild size="md" material="clear" className="min-h-11 shrink-0 self-start sm:self-auto lg:hidden" icon={<HugeiconsIcon icon={ArrowRight01Icon} />} iconPosition="end">
            <Link to="/login" search={{ next: '/app/chat' }}>{t('anon.banner.cta')}</Link>
          </GlassButton>
        </div>
      ) : null}

      <div className="flex min-h-0 flex-1">
        <section className="flex min-w-0 flex-1 flex-col" aria-label={t('nav.chat')}>
          <div ref={scrollRef} className="scroll-thin flex min-h-0 flex-1 flex-col overflow-x-hidden overflow-y-auto px-4 py-5 sm:px-6 sm:py-7">
            {!session || session.messages.length === 0 ? (
              <div className="mx-auto flex w-full max-w-[820px] flex-1 flex-col items-center">
                <EmptyState
                  title={t('chat.empty.title')}
                  body={t('chat.empty.body')}
                >
                  <div className="flex flex-wrap justify-center gap-2">
                    {starters.map((starter) => (
                      <GlassButton
                        key={starter}
                        size="md"
                        material="clear"
                        className="h-auto min-h-11 rounded-lg !px-4 py-2.5 text-start text-sm leading-snug !whitespace-normal"
                        onClick={() => pickStarter(starter)}
                      >
                        {starter}
                      </GlassButton>
                    ))}
                  </div>
                </EmptyState>
              </div>
            ) : (
              <div className="mx-auto flex w-full max-w-[820px] shrink-0 flex-col gap-7">
                {session.messages.map((message) => {
                  if (message.role === 'system') {
                    return (
                      <div key={message.id} className="fade-up mx-auto max-w-[60ch]">
                        <div className="panel-soft px-4 py-3 text-center text-sm leading-relaxed">{message.content}</div>
                      </div>
                    )
                  }
                  if (message.role === 'user') {
                    return (
                      <article key={message.id} className="fade-up ms-auto max-w-[88%] sm:max-w-[78%]">
                        <div className="panel-soft rounded-xl px-4 py-3">
                          {message.content ? <p className="whitespace-pre-line text-[15px] leading-relaxed">{message.content}</p> : null}
                          {message.attachments?.length ? (
                            <div className="mt-2 flex flex-wrap gap-1.5">
                              {message.attachments.map((name) => (
                                <span key={name} className="panel-plain inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px]">
                                  <HugeiconsIcon icon={Attachment01Icon} className="size-3.5" />
                                  <span className="max-w-[40vw] truncate">{name}</span>
                                </span>
                              ))}
                            </div>
                          ) : null}
                        </div>
                      </article>
                    )
                  }
                  return (
                    <article key={message.id} className="fade-up flex flex-col gap-3">
                      <div className="text-muted flex items-center gap-2 text-xs">
                        <img src={theme === 'dark' ? markDark : markLight} alt="" className="size-6 shrink-0 rounded-md" />
                        <span className="font-medium">Gabriel</span>
                      </div>
                      {message.trace?.length ? <ProcessPanel trace={message.trace} citations={message.citations?.length ?? 0} /> : null}
                      {message.content ? (
                        <div className="message-prose" aria-live="polite">
                          <RichText content={message.content} citations={message.citations} onCitation={(c, all) => setActive({ c, all })} />
                        </div>
                      ) : message.streaming ? (
                        <div className="flex w-full max-w-[62ch] flex-col gap-2.5" aria-hidden>
                          <div className="skeleton h-4 w-[92%]" />
                          <div className="skeleton h-4 w-[84%]" />
                          <div className="skeleton h-4 w-[60%]" />
                        </div>
                      ) : null}
                      {message.error ? (
                        <p className="panel-soft flex items-start gap-2 px-3 py-2.5 text-sm" role="alert">
                          <HugeiconsIcon icon={Alert01Icon} className="mt-0.5 size-4 shrink-0" />
                          {message.error}
                        </p>
                      ) : null}
                      {message.citations?.length ? (
                        <CitationRefs citations={message.citations} onCitation={(c, all) => setActive({ c, all })} />
                      ) : null}
                    </article>
                  )
                })}
              </div>
            )}
          </div>
          <Composer session={session} draft={draft} onDraftChange={setDraft} onSent={() => { window.setTimeout(() => { const el = scrollRef.current; if (el) el.scrollTop = el.scrollHeight }, 40) }} />
        </section>

        {active ? (
          <CitationDrawer
            active={active.c}
            all={active.all}
            onSelect={(c) => setActive((prev) => (prev ? { ...prev, c } : prev))}
            onClose={() => setActive(null)}
          />
        ) : null}
      </div>

      {active ? (
        <CitationDrawer
          active={active.c}
          all={active.all}
          onSelect={(c) => setActive((prev) => (prev ? { ...prev, c } : prev))}
          onClose={() => setActive(null)}
          mobile
        />
      ) : null}
    </div>
  )
}
