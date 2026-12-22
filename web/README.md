# Gabriel — Frontend Liquid Glass

Frontend Gabriel untuk `/app/*` + auth, dibangun dengan React 19, Vite, TypeScript, Tailwind CSS v4, dan TanStack Router. Semua kontrol kaca memakai komponen asli **Liquid Glass UI** yang disalin verbatim dari `C:\Users\Karel\code\liquid-glass\src\components\liquid-glass` — tidak ada shader, `backdrop-filter`, atau varian kaca yang ditulis ulang.

## Jalankan

```bash
pnpm install
pnpm dev          # http://127.0.0.1:5174
pnpm build        # build + salin pratinjau ke ./index.html dan ./assets
pnpm test:i18n    # cek 173 key × 4 locale
pnpm typecheck
```

`index.html` di root adalah hasil build yang bisa langsung dipratinjau. Sumber aplikasi ada di `app.html` + `src/`.

## Route

| Route | Isi |
| --- | --- |
| `/login`, `/verify` | Masuk tanpa kata sandi + verifikasi |
| `/app/chat`, `/app/chat/:sessionId` | Chat, panel Proses, sitasi, lampiran, streaming |
| `/app/rujukan?q=` | Cari 15 kitab + ringkasan |
| `/app/sumber/:sourceId` | Sumber read-only |
| `/app/muhasabah`, `/app/muhasabah/:id` | Daftar, editor, detail, unggah, status embed |
| `/app/memori` | Dua store memori + budget + hapus semua |
| `/app/langganan` | Kuota, langganan QRIS, sedekah, riwayat, perjanjian 100% |

Karena build ini memakai hash history agar aman di pratinjau statis, URL tampil sebagai `#/app/chat`. Di aplikasi produksi, ganti `createHashHistory()` menjadi `createBrowserHistory()` di `src/router.tsx`.

## Mode mock

Belum ada backend. Semua state ada di `src/lib/app-context.tsx` dan disimpan ke `localStorage` (`gabriel_state_v1`):

- Mulai sebagai **tamu**. Klik **Masuk dengan Google** di `/login` untuk menjadi user `Karel` dan mencoba semua halaman.
- Kirim chat untuk melihat streaming, panel Proses, chip sitasi, drawer rujukan, dan sumber.
- Kirim pesan yang memuat `tanpa rujukan` untuk melihat `chat.no_reference`; `terlalu cepat` / `gagal total` untuk state error.
- Klik **Tulis muhasabah** untuk editor; **Unggah dokumen** menerima `.txt/.md/.docx/.pdf/.jpg/.png/.webp` ≤ 5 MB.
- Di **Langganan**, centang perjanjian 100% dulu. Ada dua paket: Langganan (Rp25.000/bulan) dan Langganan Plus (Rp49.000/bulan). Pembayaran disimulasikan: status berubah menjadi lunas setelah ±2,6 detik dan jatah mingguan langsung 100%.
- **Kuota berbasis biaya, dua jendela**: state mengikuti bentuk `GET /api/quota` (`daily.remaining_pct` + `reset_at`, `weekly.remaining_pct`, `reset_at`, `rollover_usd`, `limit_usd`, `used_usd`) dengan kurs tetap `USD_IDR_RATE = 18500`. Jatah harian = 50% dari limit mingguan efektif (basis + rollover), reset 00.00 WIB; jatah mingguan reset Senin 00.00 WIB. Header menampilkan keduanya; dialog kuota memilih teks dari `window` (`daily` / `weekly`).
- Untuk menguji state persentase, tambahkan `?quota=12` di URL (mengisi kedua jendela; berlaku untuk tamu maupun user) atau `?quota=82&daily=90` untuk nilai berbeda. Nilai `100` / `82` / `12` / `0` bisa dicek langsung; di 0, kirim chat memunculkan dialog `quota.exhausted.daily` atau `.weekly` dan Rujukan menampilkan `ruj.quota.blocked`.
- Rollover hanya untuk `basic` dan `plus`: state minggu lama yang sudah lewat `reset_at` otomatis menggulirkan sisanya (maks 2× jatah mingguan) ke minggu baru, dan jatah harian ikut memakai limit baru. Untuk melihat baris rollover tanpa menunggu Senin, ubah `quota.weekly.rollover_usd` di `localStorage` lalu muat ulang.
- Ringkasan Rujukan otomatis menampilkan `ruj.summary.quota` saat sisa jatah setelah pencarian di bawah biaya ringkasan (mock: `$0.0009`).

## Struktur

```
src/
├─ components/
│  ├─ liquid-glass/      # komponen kit, verbatim — jangan diedit
│  ├─ AppShell.tsx       # sidebar/drawer, header, kuota, bahasa, profil, footer
│  ├─ LangMenu.tsx
│  └─ ui.tsx             # panel, QuotaBar, dialog konfirmasi, dialog terkunci
├─ i18n/                 # provider, string hasil generate, tambahan label UI
├─ lib/
│  ├─ app-context.tsx    # state + aksi mock
│  ├─ data.ts            # sesi, muhasabah, memori, sumber, billing
│  └─ pricing.ts         # satu sumber angka (PLANS, kurs 18.500, batas sedekah/muhasabah)
├─ pages/                # Login, Verify, Chat, Rujukan, Source, Muhasabah, Memori, Langganan
├─ router.tsx
└─ styles.css            # token Gabriel + layout; tanpa backdrop-filter
```

## Keputusan desain

- **Palet Gabriel**: `#f9faf8` / `#ffffff` / `#1e293b` / `#04473a` / `#14b8a6` / `#d97706` di light; `#0b1114` / `#131d22` / `#f1f5f9` / `#14b8a6` di dark. Semua warna di `styles.css` berasal dari token ini.
- **Kaca hanya di kontrol**: tombol, tab, input, dropdown, popover, dialog, toast, date picker. Sidebar, kartu, dan panel tetap 1 px border tanpa blur.
- **Latar aura + tech grid**: `.app-bg` menumpuk empat sapuan radial (teal, emerald, amber, gold) di atas kanvas, lalu grid 32 px dengan garis mayor 160 px yang memudar ke bawah. Sidebar punya aura sendiri yang lebih kuat (`.sidebar::before`) dan grid 28 px (`.sidebar::after`). Intensitas tiap mode diatur lewat token `--aura-*` dan `--grid-line*` di `styles.css`; teks redup di atas aura memakai `--gb-muted-aura` agar tetap ≥ 4.5:1.
- **Satu CTA utama per layar** (tinted glass), aksi sekunder clear glass. Ikon aksi memakai Hugeicons; pilihan pengguna memakai kata.
- **Responsif**: sidebar tetap ≥1024 px; drawer penuh di ponsel dan 340 px di tablet; composer menempel dengan `env(safe-area-inset-bottom)`; chip sitasi membungkus; target sentuh memakai kontrol `lg` (48 px) di header/composer.
- **RTL**: `dir="rtl"` + logical properties; `ar` memakai IBM Plex Sans Arabic untuk UI dan Noto Naskh Arabic untuk kutipan.
- **Logo resmi**: lockup horizontal `logo-light.png` untuk mode terang dan `logo-dark.png` untuk mode gelap, disalin dari aset PNG yang diberikan (tidak digambar ulang atau diwarnai ulang). Mark `mark-light.png` / `mark-dark.png` tersedia untuk favicon atau kebutuhan lain.
- **Teks**: 173 key × 4 locale di `src/i18n/strings.ts` + label UI tambahan di `src/i18n/extra.ts`; `pnpm test:i18n` menjaga key dan placeholder tetap sinkron.

## Yang belum ada

- Backend nyata, SSE server, auth Google asli, dan pembayaran iPaymu nyata.
- Prerender/SEO landing publik (`/`, `/gabriel`, `/janji`) — brief yang dilampirkan fokus pada `/app/*` + auth.
- `scripts/check-quotes.mjs` (khusus landing).
