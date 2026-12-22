# Landing Page Tadrus & Gabriel — Rencana Isi, Aset, dan Struktur

> **Untuk implementer:** dokumen ini mengatur **isi, struktur halaman, navigasi, dan aset** untuk dua landing page. Style, warna, tipografi, efek glass, dan design system **tidak dibahas** — semuanya milik Karel (liquid-glass, `C:\Users\Karel\code\liquid-glass`). Jangan mengarang warna, radius, shadow, atau font; pakai komponen/design system yang sudah ada.
>
> **Satu app, dua landing:** repo `tadrus/`, frontend `web/` (React 19 + Vite + TanStack Router, sama dengan plan aplikasi). Landing adalah route group publik; halaman produk (`/app/*`) ada di plan aplikasi.

**Goal:** pengunjung paham dalam 10 detik apa itu Tadrus dan Gabriel, percaya karena batas pengetahuan & rujukan jelas, lalu masuk (daftar/login).

---

## 1. Peta route & navigasi

| Route | Isi | Status akses |
|---|---|---|
| `/` | Landing **Tadrus** (perusahaan) | publik |
| `/gabriel` | Landing **Gabriel** (produk) | publik |
| `/gabriel/pengetahuan` | Halaman rincian batas pengetahuan (daftar kitab + cara rujukan diverifikasi) | publik |
| `/gabriel/faq` | FAQ (bisa juga section di `/gabriel`, halaman terpisah untuk deep-link) | publik |
| `/gabriel/harga` | Harga, langganan, donasi, perjanjian 100% penghasilan | publik |
| `/janji` | Perjanjian penggunaan penghasilan (versi penuh, bisa ditautkan dari pembayaran) | publik |
| `/login` | Masuk (email magic link + Google) | publik |

Navigasi:
- **Topbar (semua halaman publik):** kiri = logo Tadrus (klik → `/`). Tengah/kanan: `Gabriel`, `Pengetahuan`, `Harga`, `FAQ`, **pemilih bahasa (ID · EN · 中文 · العربية)**, lalu tombol `Masuk` (ke `/login`). Jika sudah login: tombol `Buka Gabriel` (ke `/app/chat`) menggantikan `Masuk`.
- **Topbar di `/gabriel`:** logo Tadrus + pemisah + wordmark `Gabriel` (klik → `/gabriel`); link: `Fitur`, `Pengetahuan`, `Harga`, `FAQ`; kanan: pemilih bahasa, `Masuk` / `Buka Gabriel`.
- **Sidebar:** hanya dipakai di `/gabriel/pengetahuan` (daftar kitab sebagai navigasi samping, klik → anchor kitab) dan `/gabriel/faq` (daftar kategori pertanyaan). Di mobile sidebar jadi panel yang dibuka dari tombol menu. Tidak ada sidebar di `/` dan `/gabriel`.
- **Footer (semua halaman):** kolom `Produk` (Gabriel, Pengetahuan, Harga, FAQ), `Tadrus` (Tentang, Kontak → `mailto:tadrus.ai@gmail.com`), `Legal` (Kebijakan Privasi, Syarat Layanan, Perjanjian 100%), baris disclaimer (§7), copyright `© 2026 Tadrus AI`, email kontak `tadrus.ai@gmail.com`.
- Tautan silang: `/` → `/gabriel` (kartu produk) dan `/gabriel` → `/` (link "Tadrus AI" di footer).

---

## 2. Landing Tadrus (`/`)

Urutan section (setiap section: satu ide, satu pesan utama):

1. **Hero**
   - H1: `AI yang tahu batas pengetahuannya.`
   - Sub: `Tadrus membangun AI open source dengan keahlian domain spesifik — dilatih, dikunci, dan dirujuk pada sumber yang bisa diperiksa.`
   - CTA utama: `Lihat Gabriel` → `/gabriel`. CTA sekunder: `Tentang Tadrus` → anchor `#tentang`.
   - Aset visual: `hero-tadrus.*` (§5).

2. **Masalah → pendekatan** (`#pendekatan`)
   - Tiga poin: `AI umum menjawab apa saja, sering tanpa sumber.` / `Domain spesifik butuh batas yang tegas.` / `Tadrus mengunci AI pada satu korpus dan mewajibkan rujukan.`
   - Tanpa angka/statistik karangan.

3. **Produk** (`#produk`)
   - Satu kartu besar: **Gabriel** — `AI harness untuk kebutuhan keislaman dan wellbeing pribadi. Terkunci pada Al-Qur'an, Asbabun Nuzul, dan Kutubut Tis'ah.` Tombol `Pelajari Gabriel` → `/gabriel`.
   - Tidak ada produk lain (v1 hanya Gabriel).

4. **Cara kerja Tadrus** (`#cara-kerja`)
   - Empat langkah bernomor: `1. Pilih domain` → `2. Kunci korpus sumber` → `3. Wajibkan rujukan yang bisa diverifikasi` → `4. Simpan memori personal pengguna`. Tiap langkah 1 kalimat.

5. **Prinsip open source** (`#open-source`)
   - Dua kalimat + 3 poin: `Korpus dan alur rujukan terbuka untuk diperiksa.`, `Kode harness dapat diaudit.`, `Batasan produk ditulis jujur, bukan disembunyikan.`
   - Jangan mengklaim lisensi spesifik sebelum Karel menetapkannya (lihat §8 keputusan).

6. **Tentang Tadrus** (`#tentang`)
   - Paragraf: `Tadrus AI membangun asisten dengan keahlian domain spesifik yang open source. Gabriel adalah produk pertama kami.`
   - Nama: `Tadrus diambil dari tadarus (تدارس) — dari akar kata darasa–yadrusu, "belajar/mempelajari"; bentuk tadaarus berarti saling mempelajari bersama.` (Sumber: KBBI "pembacaan Al-Qur'an bersama-sama"; Lisan al-Arab. Jangan mengklaim makna lain.)
   - Kontak: `tadrus.ai@gmail.com` (mailto link).
   - **Tombol repo** (di section open source & footer): `Repo Gabriel` → `REPO_GABRIEL_URL` (kode, MIT) dan `Repo korpus` → `REPO_KORPUS_URL` (15 sumber dalam semua format + vector database). URL dari `web/src/content/config.ts` (env `VITE_REPO_GABRIEL_URL`, `VITE_REPO_KORPUS_URL`); kalau env kosong → tombol tidak dirender (jangan taruh URL karangan).

7. **Penutup (CTA akhir)**
   - `Mulai dengan Gabriel.` Tombol `Buka Gabriel` → `/gabriel`.

Yang TIDAK ada di `/`: harga, testimoni, jumlah pengguna, roadmap tanggal, logo klien, newsletter.

---

## 3. Landing Gabriel (`/gabriel`)

1. **Hero**
   - Eyebrow: `Produk pertama Tadrus AI`
   - H1: `Gabriel — penjaga harianmu, dengan rujukan yang bisa diperiksa.`
   - Satu baris nama (di bawah sub, kecil): `Namanya terinspirasi Jibril (Gabriel), malaikat pembawa wahyu (QS Al-Baqarah 97–98) — penyampai pesan, bukan pengganti wahyu.`
   - Sub: `AI harness yang terkunci pada Al-Qur'an, Asbabun Nuzul, dan Kutubut Tis'ah. Menemani evaluasi harian, mingguan, bulanan, dan tahunanmu — setiap nasihat disertai sumber.`
   - CTA utama: `Mulai — gratis` → `/login` (atau `Buka Gabriel` → `/app/chat` bila sudah login). CTA sekunder: `Coba tanpa login` → `/app/chat` (mode tamu); tautan teks `Lihat batas pengetahuannya` → `/gabriel/pengetahuan`.
   - **Kotak Rujukan cepat** di bawah CTA: komponen `RujukanQuickSearch` — input `Cari di 15 kitab…` + tombol `Cari` + 3 chip contoh (`sabar`, `syukur`, `muhasabah`) + catatan kecil `Tanpa login — jatah tamu berlaku.` Submit → navigasi ke `/app/rujukan?q=<encoded>` (bukan API baru, bukan pencarian inline).
   - Aset: `hero-gabriel.*` + `ui-chat-trace.*`.

2. **Empat fitur** (tabs atau kartu, `#fitur`)
   - **Chat dengan rujukan.** `Tanya apa saja seputar ibadah, akhlak, dan kehidupan sehari-hari. Setiap jawaban menyertakan kutipan sumber yang diverifikasi — bukan ingatan model.`
   - **Muhasabah.** `Tulis, unggah, atau fotokan evaluasimu — atau minta Gabriel membuatkannya dari percakapan. Gabriel otomatis menandainya sebagai evaluasi harian, mingguan (hari Minggu), bulanan (hari terakhir bulan), atau tahunan (31 Desember).`
   - **Rujukan.** `Cari langsung di 15 kitab tanpa lewat AI: hasil pencarian dari embedding dan reranker, dengan ringkasan singkat di atasnya.`
   - **Mengingat yang penting.** `Evaluasi dan percakapanmu tersimpan di ruang pribadimu. Gabriel membacanya kembali supaya nasihatnya makin personal.`
   - Tiap fitur punya screenshot sendiri (§5).

3. **Antarmuka proses (CoT)** (`#proses`)
   - Judul: `Kamu bisa melihat cara Gabriel berpikir.`
   - Isi: `Setiap jawaban menampilkan langkah nyata: kitab yang dicari, evaluasi yang dibaca, dan pemeriksaan rujukan sebelum jawaban ditampilkan.` (Jujur: ini jejak proses, bukan curahan isi kepala model.)
   - Aset: `ui-trace-panel.*`.

4. **Batas pengetahuan** (`#pengetahuan`) — section pendek + link ke `/gabriel/pengetahuan`
   - `Gabriel hanya menjawab dari korpus ini:`
     - `Al-Qur'an (114 surah)`
     - `Asbabun Nuzul — Lubabun Nuqul, Asbabun Nuzul Al-Wahidi, Al-Inshaf`
     - `Kutubut Tis'ah — Sahih Bukhari, Sahih Muslim, Sunan An-Nasa'i, Sunan Abu Dawud, Jami' At-Tirmidzi, Sunan Ibnu Majah, Muwatta' Malik, Musnad Ahmad, Sunan Ad-Darimi`
     - `Riyadus Shalihin`
     - `Al-Adab Al-Mufrad`
   - Kalimat penutup: `Di luar itu, Gabriel akan mengatakan tidak menemukan rujukan — dan tidak mengarang.`
   - **Jangan menulis jumlah hadits per kitab** (dump Musnad Ahmad tidak lengkap; lihat §8).

5. **Cara rujukan diverifikasi** (`#rujukan`)
   - Tiga langkah: `Gabriel mencari di korpus` → `Kutipan harus sama persis dengan teks sumber` → `Rujukan yang gagal diperiksa tidak ditampilkan`.
   - Contoh visual: satu kartu rujukan (surah/ayat + teks Arab + terjemahan) dari daftar kutipan terverifikasi (§5 `quotes-verified.json`).

6. **Privasi** (`#privasi`)
   - `Ruang evaluasimu pribadi.` Tiga poin: `Setiap pengguna punya ruang pengetahuan sendiri.`, `Tidak ada pengguna lain yang bisa membuka sesi atau evaluasimu.`, `Gabriel hanya membaca milikmu saat menjawab untukmu.`

6b. **Coba Rujukan** (section ringkas di `/`, setelah kartu produk): judul `Coba cari di 15 kitab`, deskripsi, dan komponen `RujukanQuickSearch` yang sama (submit → `/app/rujukan?q=`). Ini "akses cepat": satu implementasi pencarian (halaman `/app/rujukan`), landing hanya pintu masuk.

7. **FAQ ringkas** (`#faq`) — 5 pertanyaan, link `Lihat semua FAQ` → `/gabriel/faq`
   - `Apakah Gabriel menggantikan ustaz atau ahli?` → Tidak. Gabriel alat bantu belajar dan refleksi; untuk keputusan agama yang mengikat, tanyakan kepada ahlinya.
   - `Dari mana Gabriel tahu?` → Hanya dari korpus yang tercantum di halaman Pengetahuan.
   - `Apakah Gabriel menyimpan evaluasiku?` → Ya, di ruang pribadimu, hanya untuk membacanya kembali saat menjawab untukmu.
   - `Apakah perlu kata sandi?` → Tidak. Masuk lewat tautan verifikasi email atau akun Google.
   - `Apakah gratis?` → Gabriel open source dan gratis jika kamu deploy sendiri. Di layanan tadrus.ai ada paket gratis dengan kuota harian dan mingguan, serta langganan Rp25.000/bulan.

7b. **Harga** (`#harga`) — ringkas, link `Lihat detail harga` → `/gabriel/harga`
   - Tiga pilihan:
     - `Self-host — Gratis` · `Kode Gabriel open source berlisensi MIT, sama seperti Hermes Agent. Jalankan di servermu sendiri.`
     - `Layanan tadrus.ai — Gratis` · `Kuota 60.000 token/hari dan 300.000 token/minggu.`
     - `Langganan — Rp25.000/bulan` · `Kuota naik menjadi 400.000 token/hari dan 2.600.000 token/minggu. Tanpa perpanjangan otomatis di versi ini.`
   - Satu baris jujur: `Kuota dihitung dari token yang diproses saat Gabriel menjawab. Sisa kuota harian habis saat berganti hari; sisa kuota mingguan habis saat berganti minggu; sisa kuota langganan hangus saat periode berakhir.`
   - Tombol: `Masuk untuk berlangganan` → `/login?next=/app/langganan`.
   - Pembayaran: `QRIS (via iPaymu)` — tulis apa adanya; tidak ada kartu kredit. Langganan: Rp25.000 + biaya layanan QRIS dibayar pelanggan. Sedekah: nominal pas, biaya layanan ditanggung Tadrus.

7c. **Janji 100%** (`#janji`) — section wajib, tidak boleh dihapus
   - Judul: `Ke mana uangnya pergi?`
   - Teks perjanjian (persis seperti plan aplikasi §11.5.3): `100% penghasilan yang diterima Tadrus AI dari Gabriel — dari langganan maupun donasi — digunakan untuk: (1) membantu orang-orang yang membutuhkan, anak yatim, orang miskin, dan duafa; dan (2) pengembangan produk Gabriel. Tadrus AI tidak mengambil bagian keuntungan dari penghasilan Gabriel.`
   - Tautan `Baca perjanjian lengkap` → `/janji`.
   - Donasi (form langsung di halaman, tanpa login): input `Nominal (Rp)` (≥ 1.000), `Email` (wajib, untuk laporan penyaluran), `Kata-kata` (opsional, ≤ 500 karakter), tombol `Donasi via QRIS` → memanggil `POST /api/billing/donate` lalu arahkan ke halaman bayar iPaymu. Teks: `Donasi tidak memberi keuntungan tambahan atau kuota — murni sedekah. Laporan penyaluran dikirim ke emailmu.`

7d. **Transparansi dana** (`#transparansi`) — angka publik dari `GET /api/public/funds`
   - Judul: `Laporan terbuka`
   - Empat angka (format Rupiah, diperbarui otomatis dari API; jika API gagal tampil "—" tanpa angka karangan):
     - `Total uang terkumpul`
     - `Total uang yang belum dipakai`
     - `Total uang untuk pengembangan & operasional`
     - `Total uang yang sudah disedekahkan`
   - Catatan: `Rincian penyaluran dikirim lewat email kepada para donatur.`

8. **CTA akhir**
   - `Mulai evaluasi pertamamu hari ini.` Tombol `Masuk` → `/login`.

### 3.3 `/gabriel/harga`
- Tiga kartu harga (Self-host / Gratis / Langganan Rp25.000) dengan isi persis 7b.
- Tabel perbandingan kuota: harian, mingguan, reset (`00:00 WIB` / Senin `00:00 WIB`), sisa hangus.
- Section `Bagaimana kuota dihitung`: 3 poin (token input + output tiap jawaban, termasuk pencarian sumber; gambar dihitung ±1.100 token; token embedding dan reranker ikut dihitung; embedding muhasabah ± 1 token per 3 karakter).
- Section `Donasi`: form nominal (Rp ≥ 1.000) + email + kata-kata (≤ 500), tombol `Donasi via QRIS`; teks `Donasi tidak memberi privilege apa pun.` dan `Pembayaran hanya QRIS via iPaymu.`
- Section `Perjanjian 100%`: ringkasan + link `/janji`.
- FAQ harga (5): `Apakah bisa refund?` (tidak ada refund otomatis; hubungi `tadrus.ai@gmail.com`), `Apa yang terjadi kalau kuota habis?` (tunggu reset harian/mingguan berikutnya), `Apakah sisa kuota terbawa?` (tidak), `Metode pembayaran apa?` (QRIS via iPaymu), `Apakah bisa berhenti?` (langganan tidak diperpanjang otomatis, berhenti dengan sendirinya).

### 3.4 `/janji`
- H1: `Perjanjian Penggunaan Penghasilan`
- Teks perjanjian penuh (sama dengan plan aplikasi §11.5.3) + tanggal berlaku + kontak.
- Section `Cara penyaluran`: `Penyaluran dilakukan langsung oleh pendiri Tadrus AI sebagai sedekah — bukan zakat, dan bukan melalui lembaga.`
- Section `Laporan`: `Angka ringkas (terkumpul, belum dipakai, pengembangan & operasional, sudah disedekahkan) ditampilkan di landing. Rincian dikirim lewat email kepada para donatur.`
- Kontak: `tadrus.ai@gmail.com`.

### 3.1 `/gabriel/pengetahuan`
- H1: `Apa yang Gabriel ketahui — dan apa yang tidak.`
- Tabel/daftar **15 sumber yang tertanam saat ini** (file 01–15: Qur'an; 3 Asbabun Nuzul — Lubabun Nuqul, Al-Wahidi, Al-Inshaf; 9 Kutubut Tis'ah; Riyadus Shalihin; Al-Adab Al-Mufrad) — nama Indonesia + nama Arab + jenis; tiap item punya anchor (`#al-quran`, `#lubabun-nuqul`, …). Judul section: `Pengetahuan yang tertanam saat ini (15 sumber)` — 15 sumber akan ter-embed semua saat rilis (penanaman sedang berjalan). **Gate rilis:** verifikasi 15/15 `embedded=true` sebelum deploy; jangan tampilkan jumlah hadits per kitab.
- Sidebar = daftar 15 kitab.
- Section `Yang tidak termasuk`: tafsir panjang, fatwa kontemporer, fikih mazhab rinci, terjemahan resmi Kemenag (jika belum ada di korpus), dan semua di luar 15 sumber. Sebut jujur 3 kitab yang ada di notebook tapi belum ditanam: Mu'jam Maqayis al-Lughah, Ar-Rahiq Al-Makhtum, Bulughul Maram.
- Section `Catatan kualitas data`: 1 paragraf yang menyatakan korpus berasal dari sumber digital terbuka dan bisa mengandung kelalaian penyalinan; karena itu setiap kutipan ditampilkan bersama rujukannya agar bisa diperiksa. (Kalimat ini melindungi produk secara jujur.)

### 3.2 `/gabriel/faq`
Kategori (sidebar): `Umum`, `Rujukan & pengetahuan`, `Evaluasi`, `Privasi`, `Akun`. Masing-masing 3–5 pertanyaan. Semua jawaban faktual sesuai plan aplikasi (passwordless, Minggu = mingguan, hari terakhir bulan = bulanan, 31 Desember = tahunan, satu evaluasi per tanggal, format file `.txt .md .docx .pdf`).

---

## 3.5 Lokalisasi (id · en · zh · ar)

- **Semua teks halaman** ada di lampiran `2026-12-21_211423-i18n-landing.md` — string final 4 bahasa (topbar, hero, fitur, proses, ilmu, rujukan, privasi, FAQ, harga, janji, transparansi, pengetahuan, faq, harga, janji). Eksekusi menyalin ke `web/src/content/<locale>/landing.ts`; jangan menerjemahkan ulang.
- Locale: `id` (default) · `en` · `zh` · `ar` (RTL). Pilihan: cookie `gabriel_lang` (1 tahun) + override `?lang=`; pemilih bahasa di topbar; `<html lang dir>` mengikuti locale.
- `ar`: seluruh layout dicerminkan (logical properties design system); kutipan Arab di locale lain tetap `<span lang="ar" dir="rtl">`; angka & Rupiah Latin; tanggal `Intl.DateTimeFormat(locale === 'ar' ? 'ar-u-nu-latn' : locale)`.
- Nama merek tidak diterjemahkan (`Tadrus`, `Gabriel`); nama kitab di `ar` memakai nama Arab asli (lihat i18n §3 baris `g.ilmu.*`).
- SEO: HTML prerender memakai `id`; `<link rel="alternate" hreflang>` untuk 4 locale memakai URL yang sama dengan `?lang=` (canonical = tanpa `?lang`). Catat tradeoff: SEO per-bahasa lemah tanpa prefix path — bisa ditingkatkan nanti.
- Guard: `npm run test:i18n` — key harus lengkap di 4 locale; snapshot halaman utama untuk 4 locale.
- Font Arab: **IBM Plex Sans Arabic** (UI `ar`, OFL-1.1) + **Noto Naskh Arabic** (kutipan ayat/hadits di semua locale, OFL-1.1) — self-host woff2 via @fontsource, detail di plan app §17.

## 4. Konten & aturan klaim (wajib dipatuhi)

- Sebut Gabriel `terinspirasi dari perumpamaan malaikat pembawa pesan` — **jangan** menyatakan Gabriel adalah malaikat, dan **jangan** memakai gambar makhluk bersayap/figuratif sebagai representasi Gabriel atau makhluk gaib (kaidah visual Islami). Visual Gabriel = tipografi, geometri, atau antarmuka produk.
- Jangan menulis "fatwa", "pasti benar", "tanpa kesalahan", "menggantikan ustaz".
- Setiap klaim produk harus cocok dengan plan aplikasi: jumlah fitur = 4 (Chat, Muhasabah, Rujukan, Memori), jenis evaluasi = 4, login = 2 metode, pembayaran = QRIS saja via iPaymu (fee langganan ditanggung pembeli; fee sedekah ditanggung Tadrus), bahasa = 4 (id/en/zh/ar).
- Semua kutipan Arab/terjemahan di landing diambil dari `2026-12-21_211423-quotes-verified.json` (sudah dipilih Orinthia, verbatim dari korpus `01-al-quran.txt`: `q1` Al-Baqarah 2:153 sabar, `q2` Ibrahim 14:7 syukur, `q3` Al-Hasyr 59:18 muhasabah, `q_nama` Al-Baqarah 2:97 untuk baris nama Gabriel) dan tidak boleh diketik ulang manual.
- Angka yang boleh tampil: `114 surah`, `15 kitab`, `4 jenis evaluasi`, `4 fitur`, `Rp25.000`, `60.000 token/hari`, `300.000 token/minggu`, `400.000 token/hari`, `2.600.000 token/minggu`, `100%`, `±1.100 token` (gambar), dan angka dari `/api/public/funds`. Tidak ada angka lain tanpa data. Jumlah hadits per kitab tidak ditampilkan.
- Harga & kuota harus sama persis dengan plan aplikasi §11.5; kalau angka di `config.py` berubah, teks landing ikut berubah (satu sumber: `web/src/content/pricing.ts`).
- Perjanjian 100% ditulis persis seperti plan aplikasi §11.5.3 — jangan diparafrase di halaman pembayaran.
- Disclaimer (footer + FAQ): `Gabriel adalah alat bantu belajar dan refleksi. Bukan pengganti nasihat ustaz, ahli fikih, dokter, atau tenaga kesehatan mental.`

---

## 5. Inventaris aset

Simpan di `web/public/assets/landing/`. Format: SVG untuk logo/ikon, AVIF+WebP untuk gambar (fallback PNG), ukuran ganda untuk `srcset`. Nama file persis seperti tabel.

| ID | File | Ukuran | Alt text | Dipakai di | Status |
|---|---|---|---|---|---|
| A1 | `logo-tadrus.svg` | 24×24 viewBox, monokrom | `Tadrus` | topbar, footer | **ada di design system** |
| A2 | `wordmark-tadrus.svg` | horizontal | `Tadrus AI` | topbar `/`, footer | **ada di design system** |
| A3 | `wordmark-gabriel.svg` | horizontal | `Gabriel` | topbar `/gabriel` | **ada di design system** |
| A4 | `favicon.svg`, `favicon-32.png`, `apple-touch-icon.png` | 32, 180 | — | semua | turunan A1 |
| A5 | `hero-tadrus.avif` | 1600×1000 | `Ilustrasi batas pengetahuan AI` | `/` hero | perlu dibuat |
| A6 | `hero-gabriel.avif` | 1600×1000 | `Gabriel menampilkan jawaban dengan rujukan` | `/gabriel` hero | perlu dibuat |
| A7 | `ui-chat-trace.png` | 1440×900 @2x | `Tampilan chat Gabriel dengan panel proses` | `/gabriel` pilar 1 | screenshot setelah M4 |
| A8 | `ui-muhasabah.png` | 1440×900 @2x | `Halaman Muhasabah dengan label harian, mingguan, bulanan, tahunan` | `/gabriel` fitur 2 | screenshot setelah M3 |
| A17 | `ui-rujukan.png` | 1440×900 @2x | `Halaman Rujukan: hasil pencarian kitab dan ringkasan singkat` | `/gabriel` fitur 3 | screenshot setelah M4b |
| A9 | `ui-memori.png` | 1440×900 @2x | `Halaman memori pribadi Gabriel` | `/gabriel` fitur 4 | screenshot setelah M5 |
| A10 | `ui-trace-panel.png` | 1200×800 @2x | `Panel proses: pencarian kitab dan pemeriksaan rujukan` | `/gabriel` §3 | screenshot setelah M4 |
| A11 | `rujukan-card.png` | 1000×600 @2x | `Kartu rujukan dengan nama surah dan teks ayat` | `/gabriel` §5 | screenshot setelah M4 |
| A12 | `quotes-verified.json` | JSON | — | sumber semua kutipan | **sudah dibuat** (`2026-12-21_211423-quotes-verified.json`, 4 entri verbatim) |
| A13 | `og-tadrus.png` | 1200×630 | — | `/` | perlu dibuat |
| A14 | `og-gabriel.png` | 1200×630 | — | `/gabriel`, `/gabriel/*` | perlu dibuat |
| A15 | `icon-{chat,rujukan,evaluasi,memori,privasi,proses}.svg` | 24×24, monokrom | dekoratif | section | perlu dibuat |
| A16 | `pattern-geometri.svg` | tile 512×512 | dekoratif | latar section (diserahkan ke design system) | opsional, Karel putuskan |

`quotes-verified.json` — skema:
```json
[{"id":"q1","kitab":"Al-Qur'an","ref":"Al-Baqarah 2:153","arab":"...","terjemahan":"...",
  "sumber_cek":"source:n4t5ubt7bhkg3pphjxkm","catatan":"verbatim dari korpus Pesan"}]
```
Setiap entri **wajib** dicocokkan verbatim ke teks sumber di notebook Pesan sebelum dipakai di landing (skrip cek kecil di `web/scripts/check-quotes.mjs`, gagal bila tidak cocok). Minimal 3 entri: sabar, syukur, muhasabah.

Tidak perlu aset: foto orang, ilustrasi makhluk, ikon berwarna custom, font file (font milik design system), gambar AI generatif untuk wajah.

---

## 6. Komponen & perilaku (tanpa style)

Pakai komponen liquid-glass yang sudah ada, jangan bikin varian baru:
- Tombol CTA & `Masuk` → `GlassButton` (`asChild` ke `<Link>`).
- Kartu pilar/produk, kartu rujukan → `GlassCard`.
- Tabs pilar di `/gabriel` → `GlassTabs`.
- FAQ → `GlassAccordion`.
- Menu mobile → `GlassDropdownMenu` atau `GlassDialog` (pilih satu, dipakai di semua halaman).
- Sidebar `/gabriel/pengetahuan` & `/gabriel/faq` → struktur navigasi biasa; jangan bungkus dengan efek glass tambahan.

Perilaku:
- Topbar: transparan di atas, tidak perlu sticky — keputusan Karel.
- Anchor link (`#fitur`) smooth scroll dengan offset topbar; URL hash bisa dibagikan.
- `/gabriel/pengetahuan`: klik kitab di sidebar → scroll ke anchor + item aktif ditandai (bukan warna — pakai `aria-current`).
- CTA `Masuk`/`Buka Gabriel` mengikuti status login dari `GET /api/auth/me` (tanpa flash: tampilkan `Masuk` default, ganti setelah tahu).
- Semua halaman publik harus jalan tanpa JS untuk isi utama (prerender HTML saat build) — SEO & kecepatan.
- Aksesibilitas: satu `<h1>` per halaman, heading berurutan, semua gambar punya `alt` dari tabel, FAQ memakai `button`+`aria-expanded`, kontras dan fokus milik design system.

### 6.1 Perilaku responsif landing (desktop, tablet, HP)
Breakpoint acuan: HP `< 768px`, tablet `768–1023px`, desktop `≥ 1024px`. Style milik design system; ini hanya perilaku.

| Elemen | Desktop ≥1024 | Tablet 768–1023 | HP <768 |
|---|---|---|---|
| Topbar | logo + semua link + tombol | logo + link utama + tombol, sisa link di menu | logo + tombol menu; semua link + `Masuk` pindah ke panel menu |
| Hero | teks & visual berdampingan | teks di atas, visual di bawah | teks di atas, visual di bawah, CTA lebar penuh bertumpuk |
| Kartu pilar (3) | 3 kolom | 3 kolom atau 1 kolom bertumpuk (pilih yang tidak memotong teks) | 1 kolom |
| Tabs pilar | tabs mendatar | tabs mendatar, bisa digeser | tabs mendatar bisa digeser atau jadi akordeon — pilih satu |
| Panel proses / screenshot | gambar penuh | gambar penuh | gambar penuh, tanpa potong teks |
| Sidebar `/gabriel/pengetahuan` & `/gabriel/faq` | sidebar tetap kiri | sidebar kiri lebih sempit | disembunyikan, diganti dropdown "Pilih kitab/kategori" di atas konten |
| Tabel harga / perbandingan kuota | tabel | tabel | kartu bertumpuk 1 kolom (tabel tidak boleh scroll horizontal halaman) |
| Section janji 100% | teks lebar nyaman baca | sama | sama, teks tidak terpotong |
| Footer | 4 kolom | 2 kolom | 1 kolom bertumpuk |

Aturan umum: tidak ada scroll horizontal halaman pada lebar 360px; target sentuh ≥ 44px; gambar memakai `srcset`/`sizes` sehingga tidak mengunduh 1600px di HP; teks Arab (kutipan) membungkus dan tidak memotong kata; menu mobile bisa ditutup dengan Esc dan tombol kembali; urutan baca keyboard mengikuti urutan visual. Uji di viewport 360×800, 768×1024, 1440×900.

---

## 7. SEO & metadata

| Route | `<title>` | Meta description |
|---|---|---|
| `/` | `Tadrus AI — AI domain spesifik yang terbuka untuk diperiksa` | `Tadrus membangun AI open source dengan keahlian domain spesifik. Produk pertama: Gabriel, asisten keislaman dengan rujukan terverifikasi.` |
| `/gabriel` | `Gabriel — asisten harian dengan rujukan Al-Qur'an dan Hadits` | `Chat dengan rujukan terverifikasi, evaluasi harian hingga tahunan, dan memori pribadi. Terkunci pada Al-Qur'an, Asbabun Nuzul, dan Kutubut Tis'ah.` |
| `/gabriel/pengetahuan` | `Batas pengetahuan Gabriel — 15 kitab` | `Daftar lengkap korpus Gabriel: Al-Qur'an, tiga kitab Asbabun Nuzul, dan Kutubut Tis'ah.` |
| `/gabriel/faq` | `FAQ Gabriel — Tadrus AI` | `Jawaban atas pertanyaan umum tentang Gabriel, rujukan, evaluasi, privasi, dan akun.` |
| `/gabriel/harga` | `Harga Gabriel — gratis, langganan Rp25.000/bulan, atau self-host` | `Kuota gratis 60.000 token/hari, langganan Rp25.000/bulan, donasi bebas. 100% penghasilan untuk anak yatim, orang miskin, duafa, dan pengembangan Gabriel.` |
| `/janji` | `Perjanjian Penggunaan Penghasilan — Tadrus AI` | `100% penghasilan Tadrus AI dari Gabriel digunakan untuk orang yang membutuhkan dan pengembangan produk Gabriel.` |

- OG/Twitter card per route (A13/A14), `canonical`, `lang="id"`, `robots: index` untuk publik, `noindex` untuk `/app/*` dan `/login`.
- `sitemap.xml` berisi 6 route publik; `robots.txt` mengizinkan 6 route itu, melarang `/app/`.
- Structured data: `Organization` (Tadrus) di `/`, `SoftwareApplication` + `Offer` (Gabriel, Rp25.000/bulan) di `/gabriel`, `FAQPage` di `/gabriel/faq`.
- Tanpa analytics pihak ketiga di v1. Jika nanti mau, minimal dan tanpa cookie — keputusan Karel.
- Domain belum ditentukan (§8) — pakai `SITE_URL` env.

---

## 8. Keputusan yang perlu Karel

Sudah diputuskan (21 Des 2026): 4 bahasa (id/en/zh/ar) dengan string final di `2026-12-21_211423-i18n-landing.md`; entitas usaha perseorangan NIB dengan nama "Tadrus AI"; fee langganan ditanggung pembeli, fee sedekah ditanggung Tadrus; logo/wordmark ada di design system; domain lokal dulu; Gabriel open source MIT (sama seperti Hermes Agent), gratis bila self-host, berbayar di layanan tadrus.ai; langganan tunggal Rp25.000/bulan tanpa auto-renew; donasi nominal berapa pun tanpa privilege (form email + kata-kata, tanpa login); janji 100% penghasilan (disalurkan pendiri sendiri, sedekah bukan zakat); laporan ringkas di landing, rinci via email donatur; mingguan = Minggu; precedence tahunan > bulanan > mingguan > harian; kuota 60k/hari & 300k/minggu (gratis), 400k/hari & 2,6jt/minggu (langganan); pembayaran QRIS saja via iPaymu; kontak & pengirim email `tadrus.ai@gmail.com`; Tadrus ← tadarus (saling mempelajari), Gabriel = Jibril pembawa wahyu; batas pengetahuan 15 kitab.

Masih menggantung:
1. **URL repo** — `REPO_GABRIEL_URL` dan `REPO_KORPUS_URL` (repo korpus berisi 15 sumber semua format + vector database; vector DB besar → release asset/Git LFS). Tanyakan/buat saat eksekusi; tombol repo disembunyikan bila env kosong.
2. **Domain** saat nanti dibeli (sementara `SITE_URL` env lokal).
3. **Kuota tamu** — final: 25k/hari & 60k/minggu (opsi C); teks landing tidak menyebut angka kuota tamu.

---

## 9. Verifikasi (acceptance)

1. `/`, `/gabriel`, `/gabriel/pengetahuan`, `/gabriel/faq`, `/gabriel/harga`, `/janji` bisa dibuka tanpa login, satu `<h1>` per halaman, semua link internal hidup.
1a. `RujukanQuickSearch` di `/gabriel` (hero) dan `/` (section 6b) mengarah ke `/app/rujukan?q=<query>`; tidak ada panggilan API pencarian dari landing; chip contoh mengisi query lalu submit.
2. Semua angka di halaman termasuk himpunan `{114, 15, 4, 4, Rp25.000, 60.000, 300.000, 400.000, 2.600.000, 100%}` + angka `/api/public/funds`, dan tidak ada klaim fatwa/kesempurnaan; tidak ada jumlah hadits per kitab; daftar pengetahuan = 15 sumber (01–15).
3. `check-quotes.mjs` lolos: setiap kutipan di `quotes-verified.json` cocok verbatim dengan korpus Pesan.
4. Tidak ada gambar figuratif/makhluk bersayap; tidak ada aset AI-generatif wajah.
5. Topbar & footer sama di 6 halaman; status CTA berubah sesuai login.
6. Screenshot A7–A11 diambil dari build nyata (bukan mockup), tanpa data pribadi asli.
7. `sitemap.xml` berisi 6 route; `/app/*` `noindex`.
8. Lighthouse mobile: Performance ≥ 85, Accessibility ≥ 95, SEO = 100 (isi & struktur, bukan style).
9. Harga & kuota di `/gabriel/harga` sama persis dengan `config.py` aplikasi; teks perjanjian di `/janji` dan `/gabriel` identik dengan plan aplikasi §11.5.3.
10. Responsif: semua halaman di 360×800, 768×1024, 1440×900 tanpa scroll horizontal, tanpa teks terpotong, semua CTA & menu bisa dipakai (§6.1).
11. Form donasi di `/gabriel#janji` dan `/gabriel/harga` mengirim `POST /api/billing/donate` tanpa login; validasi nominal ≥ Rp1.000, email wajib, kata-kata ≤ 500 tampil sebelum kirim.
12. Empat angka transparansi di landing sama persis dengan `GET /api/public/funds`; saat API gagal tampil "—" (bukan 0 atau angka karangan).
13. Semua harga menyebut QRIS via iPaymu; lisensi disebut MIT; kontak & pengirim email `tadrus.ai@gmail.com`.
14. 4 locale bisa di-switch dari topbar di semua halaman publik; tidak ada teks yang tertinggal di `id` saat locale lain dipilih; `ar` tampil RTL tanpa teks terpotong; angka & Rupiah tetap Latin; snapshot 4 locale lolos `test:i18n`. 
