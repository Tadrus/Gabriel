# Revisi Frontend #2 — Jatah Harian Kembali (50% dari Jatah Mingguan)

> **Untuk agent frontend (landing + aplikasi) yang sudah menerapkan `frontend-revision-biaya.md`.**
> Revisi 21 Des 2026 (keputusan Karel). Perbaikan atas revisi #1: **jatah harian tidak dihapus** — jatah harian = **50% dari jatah mingguan efektif saat itu**, reset 00:00 WIB; jatah mingguan tetap (reset Senin 00:00 WIB). Semua perubahan lain dari revisi #1 (kuota berbasis biaya USD, kurs tetap 18.500, persentase, paket Plus, rollover, `pricing.ts`, string harga landing) **tetap berlaku**.

## 1. Aturan

- `daily_limit_usd = 0,5 × weekly limit_usd` (limit mingguan efektif = basis + rollover untuk langganan). Jadi kalau rollover menaikkan limit mingguan, jatah harian ikut naik.
- Dua jendela harus sama-sama ada sisa: **harian** (00:00 WIB → sekarang) dan **mingguan** (Senin 00:00 WIB → sekarang).
- UI menampilkan **dua persentase sisa** (harian & mingguan) — tetap tanpa token/rupiah.

Contoh angka (Rp, untuk teks bantuan — UI tetap persen):

| Paket | Mingguan | Harian (= 50% mingguan efektif) |
|---|---|---|
| Tamu (`anon`) | Rp75 | Rp37,5 |
| Gratis (`free`) | Rp750 | Rp375 |
| Langganan (`basic`) | Rp3.000 (dengan rollover penuh Rp6.000) | Rp1.500 (dengan rollover penuh Rp3.000) |
| Langganan Plus (`plus`) | Rp7.500 (dengan rollover penuh Rp15.000) | Rp3.750 (dengan rollover penuh Rp7.500) |

## 2. Perubahan API

### 2.1 `GET /api/quota` — tambah `daily`
```json
{
  "plan": "anon | free | basic | plus",
  "daily":  { "remaining_pct": 90, "reset_at": "2026-12-22T00:00:00+07:00" },
  "weekly": { "remaining_pct": 82, "reset_at": "2026-12-28T00:00:00+07:00",
              "rollover_usd": 0.054, "base_limit_usd": 0.162, "limit_usd": 0.216, "used_usd": 0.038 },
  "subscription": { "active": false, "tier": null, "period_end": null }
}
```
- `daily.remaining_pct` = integer 0..100; `daily.reset_at` = besok 00:00 WIB.

### 2.2 `GET /api/auth/me` — `anon_quota` dua jendela
```json
{ "user": null, "anon": true,
  "anon_quota": {
    "daily":  { "remaining_pct": 80, "reset_at": "2026-12-22T00:00:00+07:00" },
    "weekly": { "remaining_pct": 60, "reset_at": "2026-12-28T00:00:00+07:00" }
  } }
```

### 2.3 Error 429 `quota_exhausted` — tambah field `window`
```json
{ "code": "quota_exhausted", "window": "daily | weekly", "reset_at": "..." }
```
- `window:"daily"` → jatah harian yang habis (reset besok 00:00 WIB); `window:"weekly"` → jatah mingguan (reset Senin 00:00 WIB). `reset_at` selalu dikirim.
- `anon_limit` tetap untuk tamu.
- Frontend memilih teks dialog dari `window`: `quota.exhausted.daily` atau `quota.exhausted.weekly` + `quota.reset_at`.

## 3. Perubahan UI

### 3.1 Header `/app/*`
- Tampilkan **dua indikator persentase**: `quota.daily` + `quota.remaining` dan `quota.weekly` + `quota.remaining` (mis. "Harian 90% · Mingguan 82%"). Di layar sempit boleh bertumpuk dua baris kecil, jangan disembunyikan.
- Popover: dua bar (harian & mingguan) dengan `quota.reset_daily` / `quota.reset_weekly`, nama paket (`quota.plan.*`), dan baris `quota.rollover` bila `rollover_usd > 0`. Tautan ke `/app/langganan`.
- Tamu: pakai `anon_quota.daily/weekly` dari `/api/auth/me`.

### 3.2 Dialog kuota habis (chat & rujukan)
- Baca `window` dari respons 429 → tampilkan `quota.exhausted.daily` atau `quota.exhausted.weekly` + `quota.reset_at`. Tamu tetap `anon.limit.*`.
- `ruj.quota.blocked` tetap dipakai (hasil & ringkasan sama-sama tidak muncul); `ruj.summary.quota` tetap.

### 3.3 `/app/langganan`
- Dua bar persentase: `quota.daily` dan `quota.weekly` (masing-masing `quota.remaining` + resetnya), plus baris kecil `quota.daily.rule` ("Jatah harian = 50% dari jatah mingguan.").
- Kartu paket, rollover note, fee, riwayat, sedekah — tidak berubah dari revisi #1.

### 3.4 Landing
- Tidak ada perubahan (landing tidak menampilkan angka harian).

## 4. String i18n (final 4 bahasa) — tambahan atas revisi #1

| Key | id | en | zh | ar |
|---|---|---|---|---|
| `quota.daily` | Jatah harian | Daily allowance | 每日额度 | الحصة اليومية |
| `quota.weekly` | Jatah mingguan | Weekly allowance | 每周额度 | الحصة الأسبوعية |
| `quota.reset_daily` | Kembali besok pukul 00.00 WIB | Resets tomorrow at 00:00 WIB | 明天 00:00 WIB 重置 | يُصفَّر غدًا 00:00 بتوقيت WIB |
| `quota.reset_weekly` | Kembali hari Senin pukul 00.00 WIB | Resets Monday at 00:00 WIB | 周一 00:00 WIB 重置 | يُصفَّر الاثنين 00:00 بتوقيت WIB |
| `quota.exhausted.daily` | Jatah harian habis. Lanjut besok pukul 00.00 WIB. | Daily allowance is used up. Continue tomorrow at 00:00 WIB. | 每日额度已用完，明天 00:00 WIB 继续。 | نفدت الحصة اليومية. تابع غدًا 00:00 بتوقيت WIB. |
| `quota.exhausted.weekly` | Jatah mingguan habis. Lanjut hari Senin pukul 00.00 WIB. | Weekly allowance is used up. Continue Monday at 00:00 WIB. | 每周额度已用完，周一 00:00 WIB 继续。 | نفدت الحصة الأسبوعية. تابع الاثنين 00:00 بتوقيت WIB. |
| `quota.daily.rule` | Jatah harian = 50% dari jatah mingguan. | The daily allowance is 50% of the weekly allowance. | 每日额度为每周额度的 50%。 | الحصة اليومية = 50% من الحصة الأسبوعية. |

**Diubah/dihapus dari revisi #1:** `quota.title` dihapus; `quota.exhausted` (tanpa akhiran) diganti dua key: `quota.exhausted.daily` dan `quota.exhausted.weekly`. `quota.remaining`, `quota.reset_at`, `quota.rollover`, `quota.plan.*` tetap.

## 5. `pricing.ts` — tambah jatah harian (diturunkan, bukan konstanta baru)
```ts
// daily = 50% dari limit mingguan efektif (base + rollover) — dihitung server;
// klien tidak perlu menyimpan daily_idr. Bila perlu tampil di teks bantuan:
// daily_idr = weekly_idr * 0.5  → anon 37.5, free 375, basic 1500, plus 3750
```
`PLANS` tetap seperti revisi #1 (tambahkan komentar `daily = 50% weekly`).

## 6. Gate selesai revisi #2

1. Header `/app/*` menampilkan dua persentase (harian & mingguan) dari `/api/quota`; tamu dari `anon_quota.daily/weekly`.
2. 429 `quota_exhausted` dengan `window:"daily"` → dialog `quota.exhausted.daily`; `window:"weekly"` → `quota.exhausted.weekly`; keduanya + `quota.reset_at`.
3. `/app/langganan` menampilkan dua bar + `quota.daily.rule`.
4. Tidak ada key `quota.title` / `quota.exhausted` (tanpa akhiran) yang tersisa; `npm run test:i18n` hijau 4 locale; `ar` RTL tetap benar.
5. Mode mock: `daily.remaining_pct` & `weekly.remaining_pct` bervariasi (100 / 90 / 12 / 0) dan contoh 429 dengan `window`.
6. Tidak ada perubahan lain di luar daftar ini.
