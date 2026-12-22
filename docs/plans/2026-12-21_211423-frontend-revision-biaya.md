# Revisi Frontend — Kuota Berbasis Biaya (uang) + Paket Baru

> **Untuk agent frontend (landing + aplikasi, sudah jadi).** Revisi 21 Des 2026 (keputusan Karel).
> Ringkas: kuota **tidak lagi dalam token**, tetapi dalam **biaya** — jatah ditetapkan dalam Rupiah lalu dikonversi ke USD dengan **kurs tetap 18.500**; jendela **harian dihapus**, tinggal **mingguan** (reset Senin 00:00 WIB); antarmuka **hanya menampilkan persentase sisa** (100% penuh → 0% habis). Ada **paket langganan kedua** (`plus`, Rp49.000/bln) dan **rollover** khusus langganan.
> Style/design system tidak berubah. Teks baru di bawah sudah final 4 bahasa — salin, jangan terjemahkan ulang.

## 1. Model baru (ringkas)

| Paket | Harga | Jatah bulanan | Jatah mingguan | Rollover |
|---|---|---|---|---|
| `anon` (tamu) | gratis | Rp300 | **Rp75** | tidak |
| `free` | gratis | Rp3.000 | **Rp750** | tidak |
| `basic` (Langganan) | **Rp25.000/bln** | Rp10.000 (efektif Rp10.000–12.000) | **Rp3.000** | ya, maks 2× (Rp6.000) |
| `plus` (Langganan Plus) | **Rp49.000/bln** | Rp30.000 | **Rp7.500** | ya, maks 2× (Rp15.000) |

- **Tidak ada jatah harian lagi.** Satu angka yang ditampilkan: **persentase sisa jatah mingguan**.
- Rollover hanya untuk `basic` & `plus`; `free` & `anon` tidak dapat rollover.
- Batas muhasabah tetap 60.000 karakter. Evaluasi tetap harian/mingguan/bulanan/tahunan (tidak berubah).
- Tidak ada notebook/file kustom (tidak berubah).

## 2. Perubahan kontrak API (frontend harus ikut)

### 2.1 `GET /api/quota` — bentuk baru
```json
{
  "plan": "anon | free | basic | plus",
  "weekly": {
    "remaining_pct": 82,          // integer 0..100 — INI yang ditampilkan
    "reset_at": "2026-12-28T00:00:00+07:00",
    "rollover_usd": 0.054,        // 0 bila tidak ada rollover
    "base_limit_usd": 0.162,
    "limit_usd": 0.216,           // base + rollover
    "used_usd": 0.038
  },
  "subscription": { "active": false, "tier": null, "period_end": null }
}
```
- Field lama `daily` **dihapus**. Jangan baca `daily`/`weekly.used`/`weekly.limit` lagi.
- `subscription.tier` = `"basic" | "plus" | null`.

### 2.2 `GET /api/auth/me`
```json
{ "user": null, "anon": true, "anon_quota": { "remaining_pct": 80, "reset_at": "..." } }
```
(sebelumnya `anon_quota.daily/weekly` — dihapus).

### 2.3 Kode error
- `quota_daily` dan `quota_weekly` **digabung** jadi satu: **`quota_exhausted`** (selalu ada `reset_at`).
- `anon_limit` tetap (tamu kena batas).
- Kode lain tetap: `login_required`, `not_found`, `too_long`, `invalid_date`, `amount_too_large`.

### 2.4 Billing
- `POST /api/billing/checkout` → body **`{ "kind": "subscription", "tier": "basic" | "plus" }`** (dulu tanpa `tier`). Respons tetap `{payment_id, pay_url}`.
- `GET /api/billing/history` → tiap baris tambah `tier` (`"basic" | "plus" | null`).
- `/api/billing/pledge`, `/api/billing/donate`, `/api/public/funds` — tidak berubah.

## 3. `web/src/content/pricing.ts` — ganti isinya
```ts
export const USD_IDR_RATE = 18500;            // kurs tetap, bukan realtime
export const PLANS = {
  anon:  { price_idr: 0,     weekly_idr: 75,   monthly_idr: 300,   rollover: false },
  free:  { price_idr: 0,     weekly_idr: 750,  monthly_idr: 3000,  rollover: false },
  basic: { price_idr: 25000, weekly_idr: 3000, monthly_idr: 10000, rollover: true, rollover_max_idr: 6000 },
  plus:  { price_idr: 49000, weekly_idr: 7500, monthly_idr: 30000, rollover: true, rollover_max_idr: 15000 },
} as const;
export const DONATION_MIN_IDR = 1000;
export const DONATION_MAX_IDR = 5000000;
export const EVAL_MAX_CHARS = 60000;
export const CHAT_ATTACH_MAX_IMAGES = 4;
export const ATTACH_MAX_BYTES = 5 * 1024 * 1024;
export const KITAB_COUNT = 15;
```
Hapus `SUBSCRIPTION_IDR`, `QUOTA_ANON/FREE/SUB` (daily/weekly token).

## 4. Perubahan UI per halaman

### 4.1 Header `/app/*` (indikator kuota)
- Tampilkan **persentase sisa** saja: `quota.remaining` → "Sisa 82%". Tidak ada angka token/rupiah.
- Warna/ikon milik design system; bila `< 20%` beri penanda halus (mis. teks "Sisa 12%").
- Popover saat diklik: `quota.title` ("Jatah mingguan"), bar persentase, `quota.reset_at` ("Kembali Senin, 00.00 WIB"), nama paket (`quota.plan.*`), dan bila `rollover_usd > 0` baris `quota.rollover`. Tautan ke `/app/langganan` (untuk non-langganan: "Lihat paket").
- Tamu: pakai `anon_quota.remaining_pct` dari `/api/auth/me` (atau `/api/quota` bila tersedia) + `quota.plan.anon`.

### 4.2 Chat & Rujukan — saat kuota habis (429)
- Ganti pemetaan `quota_daily`/`quota_weekly` → **`quota_exhausted`**: dialog `quota.exhausted` + `quota.reset_at` + tombol ke `/app/langganan`. Tamu → `anon.limit.*` (tetap).
- Rujukan: `ruj.quota.blocked` tetap dipakai untuk `quota_exhausted` (hasil & ringkasan sama-sama tidak muncul); `ruj.summary.quota` tetap untuk `summary_unavailable:"quota"`.
- Hapus teks "jatah harian" di mana pun.

### 4.3 Muhasabah — editor
- Penghitung: **hanya karakter** → `muh.content.count` "{n} / 60.000 karakter" (bagian "· ±{tokens} token" dihapus).
- `muh.status.deferred` tetap (waktunya = reset mingguan).
- Status embed & batas 60.000 karakter tidak berubah.

### 4.4 `/app/langganan` — dua paket + rollover
- Kartu ringkasan atas: paket saat ini (`bill.plan`), bar **persentase** (`quota.remaining`), `quota.reset_at`, dan bila ada rollover: baris `quota.rollover` + nilai persen tambahan.
- **Dua kartu langganan** (stack di HP, 2 kolom di desktop):
  - `bill.basic.title` / `bill.basic.benefit` / `bill.basic.cta` → `POST /api/billing/checkout {kind:"subscription", tier:"basic"}`.
  - `bill.plus.title` / `bill.plus.benefit` / `bill.plus.cta` → `tier:"plus"`.
  - Pakai design system (badge "Paling pas untuk sehari-hari" boleh memakai teks `bill.plus.tag` = "Paling pas untuk sehari-hari").
  - Jika user sudah `basic`: kartu `basic` tampil "aktif" (`bill.active`), kartu `plus` tampil sebagai upgrade.
- `bill.fee` di bawah tombol; `bill.rollover.note` di bawah kedua kartu; perjanjian 100% + checkbox tetap wajib sebelum bayar (tidak berubah).
- `bill.expired` untuk langganan yang berakhir (jatah kembali ke gratis).
- Riwayat: tambah kolom/label tier untuk baris langganan (pakai `bill.basic.title`/`bill.plus.title` atau `quota.plan.basic`/`quota.plan.plus`).
- Kartu sedekah tidak berubah.

### 4.5 Landing — section Harga (`/gabriel`, `/gabriel/harga`)
- Kartu paket menjadi **4**: Self-host (gratis, tetap) · **Gratis** (`g.harga.free.t` tetap, isi `g.harga.free.d` baru) · **Langganan Rp25.000** (`g.harga.basic.t/d`) · **Langganan Plus Rp49.000** (`g.harga.plus.t/d`).
- `g.harga.note`, `g.harga.bayar`, `g.faq.a5`, `faq.a1.a` diganti versi baru (§5).
- Tidak ada angka token di landing.

### 4.6 Yang TIDAK berubah
Semua halaman/route, layout, panel Proses/CoT, sitasi, tamu, muhasabah (kecuali penghitung), memori, sedekah, 4 locale + RTL, design system.

## 5. String i18n baru/ganti (final 4 bahasa)

### 5.1 App — kuota (ganti seluruh blok "Kuota")
| Key | id | en | zh | ar |
|---|---|---|---|---|
| `quota.title` | Jatah mingguan | Weekly allowance | 每周额度 | الحصة الأسبوعية |
| `quota.remaining` | Sisa {pct}% | {pct}% left | 剩余 {pct}% | المتبقي {pct}% |
| `quota.reset_at` | Kembali {time} | Resets {time} | {time} 重置 | يُصفَّر {time} |
| `quota.exhausted` | Jatah mingguan habis. Lanjut hari Senin pukul 00.00 WIB. | Weekly allowance is used up. Continue Monday at 00:00 WIB. | 每周额度已用完，周一 00:00 WIB 继续。 | نفدت الحصة الأسبوعية. تابع الاثنين 00:00 بتوقيت WIB. |
| `quota.rollover` | Termasuk sisa minggu lalu | Includes last week's leftover | 含上周结余 | يشمل متبقي الأسبوع الماضي |
| `quota.plan.anon` | Tamu | Guest | 访客 | ضيف |
| `quota.plan.free` | Gratis | Free | 免费 | مجانية |
| `quota.plan.basic` | Langganan | Subscription | 订阅 | اشتراك |
| `quota.plan.plus` | Langganan Plus | Subscription Plus | 订阅 Plus | اشتراك بلس |

**Dihapus:** `quota.daily`, `quota.weekly`, `quota.left`, `quota.exhausted.daily`, `quota.exhausted.weekly`, `quota.plan.sub`.

### 5.2 App — langganan (ganti blok `bill.sub.*`)
| Key | id | en | zh | ar |
|---|---|---|---|---|
| `bill.basic.title` | Langganan — Rp25.000/bulan | Subscription — Rp25,000/month | 订阅——Rp25,000/月 | اشتراك — Rp25,000 شهريًا |
| `bill.basic.benefit` | Jatah Rp10.000/bulan (Rp3.000/minggu). Sisa jatah mingguan terbawa ke minggu berikutnya, maksimal 2× jatah mingguan. | Allowance Rp10,000/month (Rp3,000/week). Unused weekly allowance rolls over, up to 2× the weekly allowance. | 额度 Rp10,000/月（Rp3,000/周）。每周结余可结转，最多 2 倍每周额度。 | حصة Rp10,000 شهريًا (Rp3,000 أسبوعيًا). يُرحَّل متبقي الأسبوع إلى الأسبوع التالي بحدّ أقصى ضعف الحصة الأسبوعية. |
| `bill.plus.title` | Langganan Plus — Rp49.000/bulan | Subscription Plus — Rp49,000/month | 订阅 Plus——Rp49,000/月 | اشتراك بلس — Rp49,000 شهريًا |
| `bill.plus.benefit` | Jatah Rp30.000/bulan (Rp7.500/minggu) — praktis tanpa batas untuk pemakaian sehari-hari. Sisa jatah mingguan terbawa, maksimal 2×. | Rp30,000/month allowance (Rp7,500/week) — practically unlimited for everyday use. Unused weekly allowance rolls over, up to 2×. | 额度 Rp30,000/月（Rp7,500/周）——日常使用几乎无上限。每周结余可结转，最多 2 倍。 | حصة Rp30,000 شهريًا (Rp7,500 أسبوعيًا) — بلا حدود فعليًا للاستخدام اليومي. يُرحَّل متبقي الأسبوع بحدّ أقصى الضعف. |
| `bill.plus.tag` | Paling pas untuk sehari-hari | Best for everyday use | 日常使用首选 | الأنسب للاستخدام اليومي |
| `bill.basic.cta` | Bayar via QRIS — Rp25.000 | Pay via QRIS — Rp25,000 | 通过 QRIS 支付——Rp25,000 | ادفع عبر QRIS — Rp25,000 |
| `bill.plus.cta` | Bayar via QRIS — Rp49.000 | Pay via QRIS — Rp49,000 | 通过 QRIS 支付——Rp49,000 | ادفع عبر QRIS — Rp49,000 |
| `bill.fee` | Biaya layanan QRIS ditambahkan ke harga paket dan dibayar saat checkout. | The QRIS service fee is added to the plan price and paid at checkout. | QRIS 手续费加在套餐价格之上，结算时支付。 | تُضاف رسوم QRIS إلى سعر الخطة وتُدفع عند الدفع. |
| `bill.rollover.note` | Rollover hanya untuk langganan: sisa jatah mingguan ditambahkan ke minggu berikutnya, maksimal 2× jatah mingguan (Rp6.000 untuk Langganan, Rp15.000 untuk Plus). | Rollover is for subscribers only: unused weekly allowance is added to the next week, up to 2× the weekly allowance (Rp6,000 for Subscription, Rp15,000 for Plus). | 结转仅限订阅用户：每周结余加入下周，最多 2 倍每周额度（订阅 Rp6,000，Plus Rp15,000）。 | الترحيل للمشتركين فقط: يُضاف متبقي الأسبوع إلى الأسبوع التالي بحدّ أقصى ضعف الحصة الأسبوعية (Rp6,000 للاشتراك، Rp15,000 لبلس). |
| `bill.active` | Aktif sampai {date} | Active until {date} | 有效期至 {date} | ساري حتى {date} |
| `bill.expired` | Langganan berakhir. Jatah kembali ke paket gratis; sisa jatah hangus. | Subscription ended. Your allowance returns to the free plan; leftover allowance is forfeited. | 订阅已结束。额度回到免费方案，剩余额度作废。 | انتهى الاشتراك. تعود الحصة إلى الخطة المجانية وتزول الحصة المتبقية. |

**Dihapus:** `bill.sub.title`, `bill.sub.benefit`, `bill.sub.fee`, `bill.sub.cta`, `bill.sub.active`, `bill.sub.expired`.

### 5.3 App — muhasabah
| Key | id | en | zh | ar |
|---|---|---|---|---|
| `muh.content.count` | {n} / 60.000 karakter | {n} / 60,000 characters | {n} / 60,000 字符 | {n} / 60,000 حرف |

### 5.4 Landing — harga & FAQ
| Key | id | en | zh | ar |
|---|---|---|---|---|
| `g.harga.free.d` | Jatah Rp3.000/bulan — cukup untuk sekitar 190 pesan chat. | Rp3,000/month allowance — enough for about 190 chat messages. | 每月 Rp3,000 额度——约可进行 190 条对话。 | حصة Rp3,000 شهريًا — تكفي لنحو 190 رسالة. |
| `g.harga.basic.t` | Langganan — Rp25.000/bulan | Subscription — Rp25,000/month | 订阅——Rp25,000/月 | اشتراك — Rp25,000 شهريًا |
| `g.harga.basic.d` | Jatah Rp10.000/bulan (Rp3.000/minggu). Sisa jatah mingguan terbawa ke minggu berikutnya, maksimal 2×. | Rp10,000/month allowance (Rp3,000/week). Unused weekly allowance rolls over, up to 2×. | 每月 Rp10,000 额度（每周 Rp3,000）。每周结余可结转，最多 2 倍。 | حصة Rp10,000 شهريًا (Rp3,000 أسبوعيًا). يُرحَّل متبقي الأسبوع بحدّ أقصى الضعف. |
| `g.harga.plus.t` | Langganan Plus — Rp49.000/bulan | Subscription Plus — Rp49,000/month | 订阅 Plus——Rp49,000/月 | اشتراك بلس — Rp49,000 شهريًا |
| `g.harga.plus.d` | Jatah Rp30.000/bulan (Rp7.500/minggu) — praktis tanpa batas untuk pemakaian sehari-hari. Sisa jatah mingguan terbawa, maksimal 2×. | Rp30,000/month allowance (Rp7,500/week) — practically unlimited for everyday use. Unused weekly allowance rolls over, up to 2×. | 每月 Rp30,000 额度（每周 Rp7,500）——日常使用几乎无上限。每周结余可结转，最多 2 倍。 | حصة Rp30,000 شهريًا (Rp7,500 أسبوعيًا) — بلا حدود فعليًا للاستخدام اليومي. يُرحَّل متبقي الأسبوع بحدّ أقصى الضعف. |
| `g.harga.note` | Jatah dihitung dari biaya pemrosesan dan ditampilkan sebagai persentase sisa. Jatah mingguan direset setiap Senin 00.00 WIB. Rollover hanya untuk langganan. | The allowance is measured by processing cost and shown as a percentage left. The weekly allowance resets every Monday at 00:00 WIB. Rollover is for subscribers only. | 额度按处理成本计算，并以剩余百分比显示。每周额度于周一 00:00 WIB 重置。结转仅限订阅用户。 | تُحسب الحصة من تكلفة المعالجة وتُعرض كنسبة مئوية متبقية. تُصفَّر الحصة الأسبوعية كل اثنين 00:00 WIB. الترحيل للمشتركين فقط. |
| `g.harga.bayar` | Pembayaran: QRIS via iPaymu. Langganan Rp25.000 atau Rp49.000 + biaya layanan; sedekah ditanggung Tadrus. | Payment: QRIS via iPaymu. Subscription Rp25,000 or Rp49,000 + service fee; the fee on sedekah is covered by Tadrus. | 支付方式：通过 iPaymu 使用 QRIS。订阅 Rp25,000 或 Rp49,000 + 手续费；施舍的手续费由 Tadrus 承担。 | الدفع: QRIS عبر iPaymu. الاشتراك Rp25,000 أو Rp49,000 + رسوم الخدمة؛ ورسوم الصدقة تتحمّلها Tadrus. |
| `g.faq.a5` | Gabriel open source dan gratis jika kamu deploy sendiri. Di layanan tadrus.ai ada paket gratis dengan jatah Rp3.000/bulan, langganan Rp25.000/bulan, dan Langganan Plus Rp49.000/bulan. | Gabriel is open source and free if you self-host. On the tadrus.ai service there is a free tier with a Rp3,000/month allowance, a Rp25,000/month subscription, and Subscription Plus at Rp49,000/month. | Gabriel 开源，自行部署免费。在 tadrus.ai 服务上有每月 Rp3,000 额度的免费方案、Rp25,000/月订阅，以及 Rp49,000/月的订阅 Plus。 | Gabriel مفتوح المصدر ومجاني إذا استضفته بنفسك. وفي خدمة tadrus.ai باقة مجانية بحصة Rp3,000 شهريًا، واشتراك بـ Rp25,000 شهريًا، واشتراك بلس بـ Rp49,000 شهريًا. |
| `faq.a1.a` | QRIS melalui iPaymu. Untuk langganan, biaya layanan ditambahkan ke harga paket (Rp25.000 atau Rp49.000) dan dibayar pelanggan; untuk sedekah, biaya layanan ditanggung Tadrus. | QRIS via iPaymu. For subscriptions, the service fee is added to the plan price (Rp25,000 or Rp49,000) and paid by the customer; for charity, the fee is covered by Tadrus. | 通过 iPaymu 使用 QRIS。订阅时手续费加在套餐价格（Rp25,000 或 Rp49,000）之上由客户支付；施舍时手续费由 Tadrus 承担。 | QRIS عبر iPaymu. في الاشتراك تُضاف رسوم الخدمة إلى سعر الخطة (Rp25,000 أو Rp49,000) ويتحمّلها المشترك؛ وفي الصدقة تتحمّلها Tadrus. |

**Dihapus dari landing:** `g.harga.sub.t`, `g.harga.sub.d`.

## 6. Gate selesai revisi (frontend)

1. Tidak ada lagi teks/angka token di UI (kecuali penghitung karakter muhasabah) dan tidak ada lagi "jatah harian".
2. Header `/app/*` menampilkan persentase sisa dari `weekly.remaining_pct` (tamu dari `anon_quota.remaining_pct`); 100% saat belum dipakai, 0% saat habis; popover memuat `quota.reset_at` + paket + baris rollover bila `rollover_usd > 0`.
3. 429 `quota_exhausted` → dialog `quota.exhausted` + reset; `quota_daily`/`quota_weekly` tidak dipakai lagi.
4. `/app/langganan`: 2 kartu paket (`basic` Rp25.000, `plus` Rp49.000), `bill.rollover.note`, `bill.fee`, checkout mengirim `tier`; upgrade `basic`→`plus` tampil benar; riwayat menampilkan tier.
5. Landing: 4 kartu harga (self-host, gratis, Langganan, Plus) + teks §5.4; `/gabriel/harga` sama.
6. `pricing.ts` baru dipakai (tidak ada angka literal lama); `npm run test:i18n` hijau dengan key baru/terhapus di 4 locale; `ar` RTL tetap benar.
7. Mode mock diperbarui mengikuti bentuk respons §2 (termasuk contoh `remaining_pct` 100 / 82 / 12 / 0).
8. Tidak ada perubahan lain di luar daftar ini.
