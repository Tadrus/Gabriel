# Gabriel (Tadrus AI)

Gabriel adalah AI asisten yang membantu pengguna memahami Al-Qur'an dan hadits, lengkap dengan sistem kuota berbasis biaya, langganan, donasi, dan penyaluran penghasilan untuk sedekah. Produk ini dikembangkan oleh Tadrus AI.

## Struktur repo

- `backend/` — API **FastAPI** + **PostgreSQL** (SQLAlchemy, Alembic). Kontrak implementasinya ditulis di `docs/BACKEND_CONTRACT.md`.
- `web/` — Frontend **React 19 + Vite** (TypeScript, Tailwind, i18n).
- `docs/BACKEND_CONTRACT.md` — kontrak implementasi backend (authoritative untuk sub-agent).
- `docs/plans/` — rencana produk lengkap (produk, desain, i18n, revisi).

## Menjalankan backend

```bash
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -e . pytest
```

Salin `.env.example` ke `.env` lalu isi kredensial rahasia:

```bash
cp .env.example .env
```

Jalankan migrasi dan server:

```bash
alembic upgrade head
uvicorn app.main:app --port 8000
```

## Menjalankan tes

```bash
pytest -q
```

Tes membutuhkan binary PostgreSQL lokal (atau variabel `TEST_DATABASE_URL`).

## Menjalankan dengan Docker

```bash
docker compose up
```

Menjalankan tiga service: `postgres`, `api`, dan `web`.

## Frontend

```bash
cd web
pnpm install
pnpm dev       # development server
pnpm build     # build produksi
pnpm test:i18n # tes i18n
```

> **Catatan jujur:** frontend saat ini berjalan dalam *mock mode* dengan state di `localStorage` dan **belum terhubung ke API backend**. Integrasi ke API masih menjadi pekerjaan yang akan datang.

## Secret yang dibutuhkan

- **DeepInfra API key** — untuk model LLM/embedding/reranker.
- **Gmail app password** — untuk SMTP (magic link & email).
- **Google OAuth client** — untuk login Google.
- **iPaymu VA + API key** — untuk pembayaran (langganan & donasi).