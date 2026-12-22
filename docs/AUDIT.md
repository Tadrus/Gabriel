# AUDIT — Backend Gabriel (Final Pass)

Tanggal audit: 22 Des 2026.

## Perintah dan hasil test

```
cd backend
.venv/Scripts/python.exe -m pytest -q
```

Hasil akhir: **193 passed** (sebelumnya 190; +3 test baru dari audit ini).
`tests/test_citations.py` dijalankan 3× berturut-turut: **17 passed** pada setiap
jalankan (tidak bergantung urutan / tidak flaky).

## Yang diverifikasi live vs dengan fake

| Area | Metode | Hasil |
|---|---|---|
| Uvicorn `app.main:app` port 8011, `WORKER_ENABLED=false`, DB scratch hasil migrasi | live (curl) | `GET /health` → `{"ok":true}`; `GET /api/public/funds` → 4 field rupiah; `GET /api/billing/pledge` → teks perjanjian; `GET /api/calendar/kind?date=2026-12-21` tanpa cookie → 401 `login_required`; `POST /api/auth/email` email valid → 200 `ok:true` (pengiriman SMTP gagal diam-diam, wajar); `POST /api/auth/verify` token palsu → 401 `invalid_token`; `GET /api/quota` tanpa cookie → 401 `login_required` |
| Migrasi alembic pada DB scratch (`gabriel_audit_*` di server `.test_db_url`) | live | `upgrade head` → `0001`; `downgrade base` → kosong; `upgrade head` → `0001` lagi. Berhasil. |
| i18n frontend (`web/scripts/check-i18n.mjs`) | live | passed: 178 keys × 4 locales, tanpa missing/empty/placeholder mismatch. Catatan: script ini memakai path relatif `src/i18n/strings.ts`, jadi harus dijalankan dari `web/`, bukan dari root repo. |
| Logika agent (vision, quota di dalam tool, condense, citasi, tool) | fake (`FakeLLM`, `FakeON`, `FakePayments`) | seluruh suite test hijau |

## Penyimpangan dari plan (deviasi yang diketahui)

- **Worker** dijalankan sebagai daemon thread, bukan asyncio task (plan menyebutkan
  tugas background; implementasinya thread daemon di `app/worker.py`).
- **SSE delta** dipancarkan dalam potongan (chunk) setelah setiap round model
  selesai, bukan token per token.
- **Open Notebook** — path REST untuk notebooks/sources/embed diimplementasikan
  dari catatan skill `open-notebook-api` dan **tidak pernah diuji** terhadap Open
  Notebook yang hidup karena Docker mati.
- **iPaymu** — klien dan HMAC callback hanya diverifikasi dengan layanan
  payments tiruan (`FakePayments`); kredensial sandbox di `backend/.env` tidak
  pernah dipakai live.
- **Frontend** (`web/`) masih berjalan dalam mode mock `localStorage` dan belum
  dihubungkan ke API.
- **Credential kosong di `backend/.env`**: password SMTP Gmail, klien Google
  OAuth, API key DeepInfra, dan token ON semuanya masih kosong.

## Temuan audit yang diperbaiki pada pass ini

1. **Gambar vision tidak pernah sampai ke model.** `app/agent/prompt.py
   build_messages` tidak menerima `image_data_urls`, sehingga meskipun loop
   memilih model vision, prompt final hanya berisi teks. Diperbaiki: `build_messages`
   menerima `image_data_urls` dan, bila ada, memakai bentuk content-part
   multimodal (part `text` lalu satu part `image_url` per gambar). Di-thread-kan
   lewat `loop._build_prompt` dan `run_agent_turn`; `estimate_turn_cost` kini
   menghitung `IMAGE_TOKEN_ESTIMATE` per gambar. Test baru
   `test_vision_image_sent_as_multimodal_content_parts`.

2. **Error kuota di dalam tool membunuh generator SSE.** `quota.charge` melempar
   `ApiError` saat jatah habis, dan `run_agent_turn` memanggil `execute_tool`
   tanpa perlindungan sehingga streaming mati tanpa event error. Diperbaiki:
   panggilan `execute_tool` dan `condense_if_needed` dibungkus try/except
   `ApiError` — hasilnya event error berisi `code` + field `extra` (window,
   reset_at, login_required bila ada) dan `return` tanpa menyimpan pesan
   assistant. Test baru `test_tool_quota_error_yields_sse_error_not_crash`
   (memonkeypatch `quota.charge` untuk melempar `quota_exhausted`).

3. **Pemicu condense memakai estimasi lokal, bukan token yang dilaporkan
   provider.** Plan 7.6 menyebut pemicu berasal dari `prompt_tokens` provider.
   Diperbaiki: `condense_if_needed` memakai `input_tokens` dari pesan assistant
   terbaru yang tidak null bila ada, dan jatuh ke estimasi lokal hanya bila tidak
   ada. Test baru `test_condense_triggered_by_provider_input_tokens`.

## Catatan operasional

- DB scratch `gabriel_audit_1797932591` di server `.test_db_url` sengaja
  dibiarkan ada (DROP database diblokir kebijakan pada sesi tanpa persetujuan
  pengguna); bisa dihapus manual dengan `DROP DATABASE gabriel_audit_1797932591 WITH (FORCE);`.