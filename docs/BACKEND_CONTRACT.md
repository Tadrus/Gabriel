# Gabriel Backend — Implementation Contract (authoritative for all sub-agents)

This file pins down the Python-level contract for `E:/Code/Gabriel/backend`. The product behaviour, DB schema DDL, API semantics, quota rules, billing rules, citation rules and i18n strings live in the plans at `C:/Users/Karel/.hermes/plans/2026-12-21_211423-*.md` (copied to `docs/plans/`). When the plan and this file disagree on a Python symbol name or a function signature, **this file wins**. When they disagree on behaviour, the plan wins (with the two revisions `frontend-revision-biaya.md` and `frontend-revision-biaya-2.md` applied: cost-based quota, daily = 50% of effective weekly, 4 plans anon/free/basic/plus, rollover for subscribers only, `quota_exhausted` + `window`).

Hard rules:

- Python 3.12, sync SQLAlchemy 2 + sync httpx everywhere. No asyncio in app code. SSE endpoint = sync generator in `StreamingResponse`.
- Backend NEVER returns natural-language error text. Always JSON `{"code": "<code>", ...extra}` via `ApiError`.
- Money = `Decimal` (USD) and `int` (IDR). `usage_events.cost_usd` numeric(12,6), `usd_idr_rate` numeric(10,2) = 18500.
- Every DB query is scoped by the principal from the session cookie or the anon cookie. Never from a request body.
- All DB-enforceable rules are enforced in the DDL (0001 migration = raw SQL copied verbatim from plan section 4). ORM models must match that DDL.
- No file may import `httpx` to call Open Notebook except `app/on_client.py`. No browser-visible module holds `ON_TOKEN`.
- Tests must run against a real Postgres started by `tests/conftest.py` (binaries in `C:/Program Files/PostgreSQL/18/bin`, dynamic free port, temp data dir, `alembic upgrade head`). No network access in tests. Fakes live in `tests/fakes.py`.

## 1. Layout & ownership

```
backend/
  pyproject.toml
  alembic.ini
  alembic/env.py  alembic/script.py.mako  alembic/versions/0001_initial.py
  Dockerfile
  .env.example
  app/
    __init__.py
    config.py            # settings + module constants
    errors.py            # ApiError + handlers
    db.py                # engine, SessionLocal, get_db, session_scope
    models.py            # ORM mapped to DDL
    schemas.py           # pydantic request models
    calendar_rules.py    # kind_for_date (pure)
    pricing.py           # USD cost math
    quota.py             # windows, reserve/settle/release/charge
    on_client.py         # ONClient (only place talking to Open Notebook)
    mail.py              # Mailer protocol + SmtpMailer
    mail_templates.py    # 4-locale email texts (plan i18n-app section 9)
    services.py          # Services dataclass + get_services + build_services
    main.py              # create_app()
    worker.py            # background thread: jobs + sweeps
    cli.py               # funds allocate / donor-report / allowlist
    calendar_routes.py   # GET /api/calendar/kind
    auth/__init__.py  auth/routes.py  auth/deps.py  auth/magic_link.py  auth/google.py
    evaluations/__init__.py  evaluations/routes.py  evaluations/service.py  evaluations/extract.py
    ingestion.py
    agent/__init__.py  agent/llm.py  agent/prompt.py  agent/citations.py  agent/memory.py  agent/tools.py  agent/loop.py
    chat/__init__.py  chat/routes.py
    sessions/__init__.py  sessions/routes.py
    rujukan/__init__.py  rujukan/routes.py  rujukan/service.py
    memory/__init__.py  memory/routes.py
    billing/__init__.py  billing/routes.py  billing/ipaymu.py
    public/__init__.py  public/routes.py
    sources/__init__.py  sources/routes.py
  tests/
    conftest.py  fakes.py  helpers.py
    test_calendar_rules.py  test_db_constraints.py
    test_auth.py  test_anon.py  test_memory.py
    test_evaluations.py  test_ingestion.py
    test_citations.py  test_chat.py  test_sessions.py  test_rujukan.py  test_scoping.py
    test_quota.py  test_billing.py
```

Each `*/routes.py` exposes `router = APIRouter(...)` with full paths including `/api/...`. `main.py` includes every router.

## 2. config.py

```python
class Settings(BaseSettings):   # pydantic-settings, env_file=".env", extra="ignore"
    database_url: str = "postgresql+psycopg://postgres@127.0.0.1:5432/gabriel"
    public_base_url: str = "http://localhost:5174"
    cors_origins: str = "http://localhost:5174"
    app_secret: str = "dev-insecure-secret-change-me"
    uploads_dir: str = "uploads"
    worker_enabled: bool = True
    worker_poll_seconds: float = 2.0
    worker_sweep_seconds: float = 60.0
    on_base_url: str = "http://localhost:5055"
    on_token: str = ""
    on_timeout_seconds: float = 30.0
    pesan_notebook_id: str = "notebook:4fv3sxrdd1u5g9e3sf2r"
    pesan_allowlist: str = ""            # "source:xxx=Al-Qur'an,source:yyy=Sahih Bukhari"
    deepinfra_api_key: str = ""
    deepinfra_base_url: str = "https://api.deepinfra.com/v1/openai"
    deepinfra_inference_url: str = "https://api.deepinfra.com/v1/inference"
    llm_text_model: str = "deepseek-ai/DeepSeek-V4-Flash-0731"
    llm_vision_model: str = "deepseek-ai/DeepSeek-V4-Flash-Vision-Exp"
    embed_model: str = "Qwen/Qwen3-Embedding-8B"
    rerank_model: str = "Qwen/Qwen3-Reranker-8B"
    llm_timeout_seconds: float = 60.0
    session_ttl_days: int = 7
    magic_link_ttl_minutes: int = 15
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = ""
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = "tadrus.ai@gmail.com"
    smtp_password: str = ""
    mail_from: str = "Tadrus AI <tadrus.ai@gmail.com>"
    ipaymu_va: str = ""
    ipaymu_api_key: str = ""
    ipaymu_base_url: str = "https://sandbox.ipaymu.com/api/v2"
    context_limit_tokens: int = 250000
    condense_trigger_tokens: int = 125000
    condense_tail_tokens: int = 25000
    max_tool_rounds: int = 5

    @property
    def allowlist(self) -> dict[str, str]: ...      # source_id -> kitab name, parsed from pesan_allowlist
    @property
    def cors_origin_list(self) -> list[str]: ...

def get_settings() -> Settings          # lru_cache
def reset_settings_cache() -> None
```

Module constants in `config.py`:

```python
USD_IDR_RATE = 18500
TZ_NAME = "Asia/Jakarta"
EVAL_MAX_CHARS = 60000
EXTRACT_MAX_CHARS = 60000
MAX_ATTACH_BYTES = 5 * 1024 * 1024
MAX_CHAT_IMAGES = 4
MAX_MESSAGE_CHARS = 100000
MEMORY_LIMITS = {"user": 1500, "notes": 2000}
PLAN_WEEKLY_IDR = {"anon": 75, "free": 750, "basic": 3000, "plus": 7500}
PLAN_ROLLOVER_MAX_IDR = {"anon": 0, "free": 0, "basic": 6000, "plus": 15000}
SUBSCRIPTION_PRICE_IDR = {"basic": 25000, "plus": 49000}
DONATION_MIN_IDR = 1000
DONATION_MAX_IDR = 5000000
PRICES_USD_PER_1M = {
    "text": {"in": 0.06, "cached": 0.015, "out": 0.18},
    "vision": {"in": 0.44, "cached": 0.014, "out": 1.32},
    "embed": 0.01,
    "rerank": 0.05,
}
IMAGE_TOKEN_ESTIMATE = 1100
KITAB_CANDIDATES = 20
KITAB_TOP = 8
RERANK_CANDIDATES = 40
RERANK_TOP = 20
PROMPT_VERSION = "gabriel-v1"
PLEDGE_TEXT = "Perjanjian Penggunaan Penghasilan. 100% penghasilan yang diterima Tadrus AI dari Gabriel — dari langganan maupun donasi — digunakan untuk: (1) membantu orang-orang yang membutuhkan, anak yatim, orang miskin, dan duafa, yang disalurkan langsung oleh pendiri Tadrus AI sebagai sedekah; dan (2) pengembangan produk Gabriel. Tadrus AI tidak mengambil bagian keuntungan dari penghasilan Gabriel. Rincian penyaluran dilaporkan melalui email kepada para donatur; ringkasan angkanya ditampilkan di halaman publik."
IMAGE_MIMES = {"image/jpeg", "image/png", "image/webp"}
DOC_MIMES = {"text/plain", "text/markdown", "application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
EVAL_UPLOAD_EXTS = {".txt", ".md", ".docx", ".pdf", ".jpg", ".jpeg", ".png", ".webp"}
LOCALES = ("id", "en", "zh", "ar")
```

`pesan_allowlist` parsing: split on `,`, each entry `source_id=kitab name` (strip). Empty setting -> empty dict (fail closed: no kitab search results).

## 3. errors.py

```python
class ApiError(Exception):
    def __init__(self, code: str, status: int = 400, **extra: Any): ...
    # .code, .status, .extra

def install_error_handlers(app: FastAPI) -> None
```
`ApiError` handler -> `JSONResponse({"code": code, **extra}, status_code=status)`. `RequestValidationError` handler -> 422 `{"code": "invalid_request", "detail": [...]}`.

Codes used: `invalid_request` (422), `invalid_token` (401), `login_required` (401), `not_found` (404), `too_long` (422), `invalid_date` (422), `amount_too_large` (422), `quota_exhausted` (429, extra `window`, `reset_at`), `anon_limit` (429, extra `login_required: true`, `window`, `reset_at`), `rate_limited` (429, extra `reset_at`), `email_not_verified` (403), `model_error` (502), `billing_unavailable` (503), `no_reference` (SSE only).

## 4. db.py / models.py

`db.py`: `engine` (from `get_settings().database_url`, `pool_pre_ping=True`), `SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)`, `get_db()` FastAPI dependency yielding a session and closing it, `session_scope()` contextmanager.

`models.py`: `Base(DeclarativeBase)`. Classes (table name):
- `User` (users): id UUID pk default gen_random_uuid(), email str, email_verified_at, google_sub, locale, created_at
- `LoginToken` (login_tokens): id, email, token_hash, expires_at, used_at, ip, user_agent, created_at
- `AuthSession` (sessions): id, user_id, token_hash, expires_at, revoked_at, last_seen_at, created_at
- `OnNotebook` (on_notebooks): user_id pk, on_notebook_id, created_at
- `Evaluation` (evaluations): id, user_id, eval_date (date), kind, title, content, created_via, on_source_id, embed_status, embed_after, embed_error, created_at, updated_at
- `AnonSession` (anon_sessions): id, token_hash, ip (str, inet column), user_agent, created_at, last_seen_at, expires_at, merged_into_user_id, merged_at
- `ChatSession` (chat_sessions): id, user_id, anon_id, title, summary, created_at, updated_at
- `Message` (messages): id, session_id, role, content, citations (JSONB list), trace (JSONB list), model, input_tokens, output_tokens, created_at
- `ChatAttachment` (chat_attachments): id, message_id, kind, filename, mime, size_bytes, storage_path, extracted_text, created_at
- `Memory` (memories): user_id pk, store pk, content, updated_at
- `MemoryRevision` (memory_revisions): id, user_id, store, content, replaced_at
- `UsageEvent` (usage_events): id, user_id, anon_id, session_id, message_id, model, kind, input_tokens, cached_tokens, output_tokens, images, cost_usd, usd_idr_rate, status, created_at
- `Payment` (payments): id, user_id, kind, tier, amount_idr, donor_email, donor_message, provider, locale, fee_direction, provider_ref, provider_payload (JSONB), fee_idr, status, paid_at, created_at
- `Subscription` (subscriptions): user_id pk, payment_id, tier, period_start, period_end, status, created_at
- `FundAllocation` (fund_allocations): id, category, amount_idr, note, occurred_on, created_at
- `Job` (jobs): id, kind, payload (JSONB), status, attempts, run_after, last_error, created_at, updated_at

Use `server_default=text("now()")` / `text("gen_random_uuid()")` where the DDL has defaults, `default` for Python-side values where convenient. ORM does not need to redeclare CHECK constraints (DDL owns them), but must declare PK/FK/unique so joins and flushes behave.

`alembic/versions/0001_initial.py`: `upgrade()` executes the raw DDL of plan section 4 statement by statement (`op.execute(...)` per statement, in order: extensions, tables, indexes). `downgrade()` drops tables in reverse dependency order + indexes fall with tables. `alembic/env.py` reads `DATABASE_URL` env (fallback `get_settings().database_url`) and sets `sqlalchemy.url` on the config so `alembic upgrade head` works from CLI and programmatically (`alembic.command.upgrade`).

## 5. calendar_rules.py

```python
WEEKLY_WEEKDAY = 6            # Sunday
TZ = ZoneInfo("Asia/Jakarta")
def local_date(now_utc: datetime) -> date
def kind_for_date(d: date) -> str   # tahunan > bulanan > mingguan > harian
def today_wib(now_utc: datetime | None = None) -> date
```

## 6. pricing.py

```python
def estimate_tokens(text: str) -> int                 # ceil(len/4), min 1
def llm_cost_usd(kind: str, input_tokens: int, cached_tokens: int, output_tokens: int) -> Decimal
    # kind in ("text","vision"); uncached = max(0, input - cached)
def embed_cost_usd(tokens: int) -> Decimal
def rerank_cost_usd(tokens: int) -> Decimal
def idr_to_usd(idr: int | Decimal) -> Decimal         # / USD_IDR_RATE
def plan_weekly_usd(plan: str) -> Decimal
def q6(value: Decimal) -> Decimal                     # quantize 0.000001
```

## 7. quota.py

```python
@dataclass
class QuotaState:
    plan: str
    base_limit_usd: Decimal
    rollover_usd: Decimal
    limit_usd: Decimal
    weekly_used_usd: Decimal        # settled + reserved inside current week
    daily_limit_usd: Decimal        # 0.5 * limit_usd
    daily_used_usd: Decimal
    daily_reset_at: datetime        # aware, next 00:00 WIB
    weekly_reset_at: datetime       # aware, next Monday 00:00 WIB
    subscription_active: bool
    subscription_tier: str | None
    subscription_period_end: datetime | None
    @property def remaining_daily_usd(self) -> Decimal
    @property def remaining_weekly_usd(self) -> Decimal
    @property def remaining_usd(self) -> Decimal
    def blocking_window(self, estimate_usd: Decimal) -> str | None   # "daily" | "weekly" | None ; both blocked -> "weekly"
    def daily_api(self) -> dict     # {"remaining_pct": int, "reset_at": iso str}
    def weekly_api(self) -> dict    # {"remaining_pct": int, "reset_at": iso, "rollover_usd": float, "base_limit_usd": float, "limit_usd": float, "used_usd": float}
    def to_api(self) -> dict        # {"plan", "daily", "weekly", "subscription": {"active", "tier", "period_end" iso|null}}
    def to_anon(self) -> dict       # {"daily": {...}, "weekly": {"remaining_pct","reset_at"}}

def week_bounds(now: datetime) -> tuple[datetime, datetime]      # Monday 00:00 WIB .. next Monday 00:00 WIB (aware UTC)
def prev_week_bounds(now: datetime) -> tuple[datetime, datetime]
def day_bounds(now: datetime) -> tuple[datetime, datetime]
def current_plan(db, user_id: UUID | None, now: datetime | None = None) -> str
    # anon -> "anon"; no active subscription -> "free"; active subscription (status active and period_end > now) -> tier.
    # lazily flips a subscription row to 'expired' when period_end <= now.
def quota_state(db, *, user_id=None, anon_id=None, now=None) -> QuotaState
def ensure_headroom(db, *, user_id=None, anon_id=None, estimate_usd: Decimal, now=None) -> None
def reserve(db, *, user_id=None, anon_id=None, model: str, kind: str, estimate_usd: Decimal,
            session_id=None, message_id=None, input_tokens=0, cached_tokens=0, output_tokens=0,
            images=0, now=None) -> int
def settle(db, event_id: int, *, input_tokens: int, cached_tokens: int, output_tokens: int,
           cost_usd: Decimal, images: int = 0, model: str | None = None) -> None
def release(db, event_id: int) -> None
def charge(db, *, user_id=None, anon_id=None, model: str, kind: str, cost_usd: Decimal,
           input_tokens=0, cached_tokens=0, output_tokens=0, images=0, session_id=None,
           message_id=None) -> int
```

Rules:
- Rollover: only when `plan in ("basic","plus")`, subscription active now, `subscriptions.period_start <= prev_week_start`, `subscriptions.tier == plan`. `rollover = min(max(0, base - used_prev_week), base)`. `limit = base + rollover`.
- `used_*` = SUM(cost_usd) of usage_events for the principal in the window (all statuses).
- `remaining_pct = clamp(round_half_up(100 * max(0, limit - used) / limit), 0, 100)`; limit 0 -> 0.
- `reserve`: one transaction: `SELECT pg_advisory_xact_lock(hashtext(:key))` where key = `"quota:" + str(user_id or anon_id)`; compute state; if `blocking_window(estimate)` -> rollback and raise `ApiError("anon_limit" if anon else "quota_exhausted", 429, window=w, reset_at=iso, **({"login_required": True} if anon else {}))`; else INSERT usage_events(status="reserved", cost_usd=q6(estimate), usd_idr_rate=USD_IDR_RATE, model, kind, tokens/images passed) and COMMIT; return id.
- `settle`: UPDATE row -> status="settled", actual tokens, cost_usd=q6(cost), model if given; commit.
- `release`: DELETE row; commit.
- `charge` = reserve with estimate == cost then settle with the same numbers (single-shot cost for embed/rerank/summary).
- `ensure_headroom`: no lock, just raise the same ApiError if blocked (used by chat/rujukan before starting a stream).

## 8. on_client.py

```python
class ONError(Exception): ...
class ONClient:
    def __init__(self, base_url: str, token: str = "", timeout: float = 30.0): ...
    def health(self) -> bool
    def list_sources(self, notebook_id: str | None = None, limit: int = 100, offset: int = 0) -> list[dict]
    def create_notebook(self, name: str, description: str = "") -> str      # returns "notebook:..."
    def create_text_source(self, notebook_id: str, title: str, content: str) -> str   # returns "source:..."
    def link_source(self, notebook_id: str, source_id: str) -> None         # 409/duplicate is success
    def source_status(self, source_id: str) -> dict                         # {"status": "completed"|"running"|"failed", "error": str|None}
    def source_embedded(self, source_id: str) -> bool
    def embed_source(self, source_id: str) -> None                          # POST /api/embed
    def delete_source(self, source_id: str) -> None                         # 404 is success
    def search(self, query: str, type: str = "vector", limit: int = 20) -> list[dict]
```

`search` posts `{"query", "type", "limit", "search_sources": True, "search_notes": False}` and normalizes each raw item to
`{"id": str, "source_id": str | None, "text": str, "score": float, "title": str, "raw": dict}`:
- `source_id` = `id` when it starts with `source:`; else raw `parent_id` when it starts with `source:`; else None (source_insight / notes -> None, filtered out by callers).
- `text` = join of raw `matches` (strings or dicts with `text`/`content`), else raw `content`/`snippet`/`text`; `title` = raw `title` or "".
- `score` = float(raw `similarity`) if present else (1/(1+relevance) if relevance present else 0.0).
- Header: `Authorization: Bearer <token>` only when token non-empty. Non-2xx -> `ONError`.

## 9. services.py / mail.py / mail_templates.py

```python
@dataclass
class Services:
    settings: Settings
    on: Any            # ONClient or fake
    llm: Any           # LLM protocol or fake
    mailer: Any        # Mailer protocol or fake
    payments: Any      # Payments protocol or fake

def get_services(request: Request) -> Services      # request.app.state.services
def build_services(settings: Settings) -> Services  # lazy imports of ONClient, DeepInfraLLM, SmtpMailer, IpaymuClient
```

`mail.py`: `class Mailer(Protocol): def send(self, to: str, subject: str, body: str) -> None`; `class SmtpMailer` (smtplib STARTTLS, login, sendmail with `mail_from`; raises on failure).

`mail_templates.py`: copy the exact 4-locale strings from `docs/plans/2026-12-21_211423-i18n-app.md` section 9 (`mail.magic.*`, `mail.donasi.*`, `mail.report.*`). API:
```python
def render(key: str, locale: str, **kwargs) -> tuple[str, str]   # key in ("magic", "donasi", "report"); returns (subject, body); unknown locale -> "id"
```

## 10. auth

`auth/deps.py`:
```python
@dataclass(frozen=True)
class Principal:
    user_id: UUID | None = None
    anon_id: UUID | None = None
    @property def is_anon(self) -> bool
    @property def is_user(self) -> bool
    def require_user(self) -> UUID          # raises ApiError("login_required", 401) for anon/None

COOKIE_SESSION = "gabriel_session"
COOKIE_ANON = "gabriel_anon"
COOKIE_OAUTH = "gabriel_oauth_state"

def set_cookie(response: Response, name: str, value: str, max_age: int, settings: Settings) -> None
def clear_cookie(response: Response, name: str) -> None
def current_user(request: Request, db: Session) -> User | None      # valid non-revoked non-expired session cookie -> User; touches last_seen_at (best effort)
def get_principal(request: Request, db: Session) -> Principal       # user first, else anon cookie; Principal() when neither
def ensure_anon_principal(request: Request, db: Session) -> Principal
    # if user -> user principal; if valid anon cookie -> touch last_seen_at & expires_at = now + 24h -> principal;
    # else create anon session (rate limits below), store raw token on request.state.new_anon_token -> principal
def attach_anon_cookie(response: Response, request: Request) -> None   # sets gabriel_anon cookie when request.state.new_anon_token present (max_age 86400)
def merge_anon_into_user(db: Session, anon_id: UUID, user_id: UUID) -> None
    # one transaction: UPDATE chat_sessions SET user_id=:u, anon_id=NULL WHERE anon_id=:a (skip rows that would violate unique? there is no unique on chat_sessions) ;
    # UPDATE anon_sessions SET merged_into_user_id=:u, merged_at=now(); commit
def check_anon_rate(db: Session, ip: str | None, now=None) -> None
    # 3 new anon sessions / IP / 24h ; 2 active (expires_at > now, merged_into_user_id is null) / IP ;
    # 20 usage_events joined to anon_sessions of that IP in the last hour. Violations -> ApiError("anon_limit", 429, login_required=True, window="weekly", reset_at=weekly reset iso)
```

`auth/magic_link.py`:
```python
def create_token(db: Session, email: str, ip: str | None, user_agent: str | None) -> tuple[LoginToken, str]
    # rate limits: 5/hour per email, 20/hour per IP (count login_tokens) -> ApiError("rate_limited", 429, reset_at=...)
    # invalidate old open token for email (used_at=now), insert new (hash = sha256(raw).hexdigest(), ttl = settings.magic_link_ttl_minutes)
def verify_token(db: Session, raw: str) -> LoginToken | None   # hmac.compare_digest on hash, unused, not expired
def consume_token(db: Session, token: LoginToken) -> None
def normalize_email(email: str) -> str
```

`auth/google.py`:
```python
def build_auth_url(settings: Settings, state: str, code_verifier: str) -> str
def exchange_and_verify(settings: Settings, code: str, code_verifier: str) -> dict
    # httpx token exchange + id_token verify via Google JWKS (PyJWT PyJWKClient); checks aud, iss in ("accounts.google.com","https://accounts.google.com"), exp;
    # returns {"sub", "email", "email_verified": bool, "name"}
def sign_state(settings: Settings, payload: dict) -> str
def unsign_state(settings: Settings, value: str) -> dict | None   # HMAC-SHA256 with app_secret, base64url, exp check
```

`auth/routes.py` endpoints (router prefix `/api/auth`):
- `POST /email` body `{"email"}` -> always 200 `{"ok": true}` (even invalid format? validate format -> 422 `invalid_request` only for malformed email; valid-format unknown email still 200). Sends magic email in user's locale (existing user -> `users.locale`, else `id`). Link = `settings.public_base_url + "/verify?token=" + raw`.
- `POST /verify` body `{"token"}` -> 200 `{"ok": true, "user": {...}, "merged": bool}`; invalid/reused/expired -> 401 `invalid_token`. Upserts user, sets email_verified_at, creates `sessions` row (ttl days), merges anon cookie if present (clears anon cookie, sets merged=true).
- `GET /google/start` -> 302 to Google; sets signed oauth cookie (state + verifier, 10 min).
- `GET /google/callback?code=&state=` -> verify state, exchange; `email_verified` false -> 403 `email_not_verified`; find by google_sub, else by email, else create; set google_sub; session; merge anon; 302 to `public_base_url + "/app/chat"`.
- `GET /me` -> `{"user": {"id","email","locale","timezone":"Asia/Jakarta"} | null, "anon": bool, "anon_quota": state.to_anon() | null}` (anon_quota present when anon principal exists; for user null).
- `PATCH /me` body `{"locale"}` -> updates users.locale (401 login_required for anon), returns `{"ok": true, "locale": ...}`.
- `POST /logout` -> revoke session (revoked_at=now), clear cookie, 200 `{"ok": true}`.

Session cookie: `gabriel_session=<raw>`, httponly, samesite="lax", secure iff public_base_url starts with https, path="/", max_age = ttl_days*86400.

## 11. evaluations

`evaluations/extract.py`:
```python
def extract_document(filename: str, data: bytes) -> str
    # .txt/.md -> utf-8 decode (errors="replace"); .docx -> python-docx paragraphs; .pdf -> pymupdf text (if empty -> ApiError("invalid_request", 422) "scanned pdf");
    # reject other extensions; result trimmed; if len > EXTRACT_MAX_CHARS -> ApiError("too_long", 422)
def sniff_image_mime(data: bytes) -> str | None     # magic bytes jpeg/png/webp
```

`evaluations/service.py`:
```python
@dataclass
class SaveResult:
    id: UUID
    kind: str
    embed_status: str
    replaced: bool

def save_evaluation(db: Session, *, user_id: UUID, eval_date: date, title: str, content: str,
                    created_via: str = "page", replace: bool = True) -> SaveResult
def get_evaluation(db: Session, user_id: UUID, evaluation_id: UUID) -> Evaluation     # 404 not_found
def list_evaluations(db, user_id, date_from: date | None = None, date_to: date | None = None,
                     kind: str | None = None) -> list[Evaluation]
def delete_evaluation(db, user_id: UUID, evaluation_id: UUID) -> None                 # DB delete + enqueue delete_on_source job when on_source_id
def enqueue_ingest(db, evaluation_id: UUID, *, reindex: bool = False, run_after=None) -> None
def evaluation_source_ids(db, user_id: UUID) -> dict[str, Evaluation]                 # on_source_id -> Evaluation
```
Rules: `eval_date` default today WIB; future -> `invalid_date`; title = btrim 1..200; content = content.strip() 1..EVAL_MAX_CHARS (empty -> `invalid_request`; too long -> `too_long`); kind = `kind_for_date`; upsert on `(user_id, eval_date)` (existing row updated: title, content, kind, embed_status="pending", embed_error=None, embed_after=None, updated_at=now; enqueue reindex if on_source_id exists else ingest); created_via only on insert.

`evaluations/routes.py` (all require user; anon -> 401 `login_required`):
- `POST /api/evaluations` body `{"eval_date"?, "title", "content"}` -> 200 `{"id","kind","embed_status","replaced"}` (201 status not required; use 200).
- `POST /api/evaluations/upload` multipart `file`, form `eval_date?`, `title?`. Text docs -> save -> same JSON as POST. Images -> transcribe via vision model (services.llm.chat with image data URL, fixed prompt "Salin teks pada gambar apa adanya. Jangan menambah atau mengubah."), charge kind="transcribe" (llm vision cost), return 200 `{"needs_confirmation": true, "content": text, "eval_date": iso, "kind": kind, "transcription": true}` WITHOUT saving. Other ext/mime -> 422 `invalid_request`. > MAX_ATTACH_BYTES -> 422 `too_long`.
- `GET /api/evaluations?from=&to=&kind=` -> list `[{"id","eval_date","kind","title","embed_status","created_via"}]` ordered eval_date desc.
- `GET /api/evaluations/{id}` -> `{"id","eval_date","kind","title","content","created_via","embed_status","embed_after","embed_error","created_at","updated_at"}`.
- `PATCH /api/evaluations/{id}` body optional `{"eval_date","title","content"}` -> if eval_date changed recompute kind (and re-check uniqueness: conflict with another row on that date -> 422 `invalid_request`); if content changed -> embed_status="pending", embed_error=None, embed_after=None, enqueue reindex; returns detail JSON.
- `DELETE /api/evaluations/{id}` -> 200 `{"ok": true}`.
- `POST /api/evaluations/{id}/retry` -> sets embed_status="pending", embed_error=None, embed_after=None, enqueues reindex (or ingest) -> `{"ok": true}`.

## 12. ingestion.py / worker.py

```python
def enqueue(db, kind: str, payload: dict, run_after: datetime | None = None) -> int
def claim_job(db, now=None) -> Job | None         # SELECT ... WHERE status='queued' AND run_after<=now ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED; set status='running', attempts+=1; commit
def finish_job(db, job: Job, error: str | None = None) -> None    # done | failed (+last_error)
def process_next_job(db, services, now=None) -> bool
def run_job(db, services, job: Job) -> None
def ingest_evaluation(db, services, evaluation_id: UUID, *, reindex: bool = False, now=None) -> None
def embed_deferred(db, services, now=None) -> int
def sweep(db, services, now=None) -> None
```
`ingest_evaluation` (plan 6.2): ensure `on_notebooks` row (create notebook `Gabriel — <user_id>`); if reindex and evaluation.on_source_id -> `services.on.delete_source` then clear on_source_id; create source with content `f"EVALUASI {kind.upper()} — {eval_date.isoformat()}\n\n{content}"`, title `f"Evaluasi {kind} {eval_date.isoformat()}"`; store on_source_id; `link_source`; poll `source_status` (2s, timeout 120s, injectable `sleep` via `services.settings.worker_poll_seconds`? use module-level `_sleep = time.sleep` so tests monkeypatch it); then embedding: `est = embed_cost_usd(estimate_tokens(content))`; `state = quota_state(db, user_id=evaluation.user_id)`; if `state.blocking_window(est)` -> `embed_status="deferred"`, `embed_after = daily_reset_at if window=="daily" else weekly_reset_at`, commit, return. Else reserve(kind="embed", model=settings.embed_model, estimate_usd=est, session_id=None) -> on ONError release + mark failed with error; success -> settle(actual tokens=estimate_tokens(content), cost_usd=est) -> `embed_source` -> poll `source_embedded` (timeout 300s) -> `embed_status="embedded"`, embed_error=None, embed_after=None, commit. ON failure: `embed_status="failed"`, `embed_error=str(e)` (truncate 1000), job retried up to 3 times by re-enqueue with run_after backoff 30s/2m/10m (attempts tracked in job), then failed.

`sweep`: (1) deferred evaluations with embed_after <= now -> set pending + ingest inline; (2) delete anon_sessions expired (expires_at < now) — cascade; (3) delete usage_events status='reserved' older than 10 minutes; (4) payments pending older than 24h -> expired; (5) subscriptions active with period_end <= now -> expired.

`worker.py`: `start_worker(app) -> None` starts a daemon thread looping: `process_next_job` each `worker_poll_seconds`, `sweep` each `worker_sweep_seconds`; stop event on `app.state.worker_stop`; `stop_worker(app)`. Log exceptions, never crash the thread.

## 13. agent

`agent/llm.py`:
```python
@dataclass
class ToolCall: id: str; name: str; arguments: dict
@dataclass
class LLMResult: content: str; tool_calls: list[ToolCall]; input_tokens: int; cached_tokens: int; output_tokens: int; model: str
class LLMError(Exception): ...
class DeepInfraLLM:
    def __init__(self, settings: Settings): ...
    def chat(self, *, model: str, messages: list[dict], tools: list[dict] | None = None,
             tool_choice: str = "auto") -> LLMResult
    def rerank(self, query: str, documents: list[str]) -> list[float]
```
`chat`: POST `{deepinfra_base_url}/chat/completions`, body `{"model", "messages", "tools", "tool_choice"}` only when tools given; NEVER send `max_tokens`. Parse `choices[0].message.content`, `tool_calls` (arguments = json.loads, tolerate bad JSON -> {}), `usage.prompt_tokens`, `usage.completion_tokens`, `usage.prompt_tokens_details.cached_tokens` (default 0). `rerank`: POST `{deepinfra_inference_url}/{rerank_model}` with `{"queries": [query], "documents": documents}`; accept response `{"scores": [...]}` or `{"scores": [[...]]}` or `{"data": [{"index", "relevance_score"}]}`; return one float per document in input order; any failure -> `LLMError`.

`agent/citations.py`:
```python
@dataclass
class RetrievedChunk:
    source_id: str
    kitab: str
    ref: str
    text: str
    score: float = 0.0

@dataclass
class CitationResult:
    content: str
    citations: list[dict]     # [{"n","source_id","kitab","ref","arab","terjemahan","quote","verified": True}]
    total: int                # candidates offered by the model
    valid: int

def normalize_arabic(text: str) -> str        # strip U+064B-U+0652, U+0640, collapse whitespace, strip, casefold
def split_arabic(text: str) -> tuple[str, str]  # (arabic runs, remaining text trimmed to 1200 chars)
def extract_ref(text: str) -> str             # best-effort ref token: "S:<surah>:<ayah>" -> "<surah>:<ayah>"; else "hadits <number>"; else ""
def parse_model_output(content: str) -> tuple[str, list[dict]]   # strip the last fenced json block containing "citations"; return (text_without_block, candidates)
def finalize(content: str, retrieved: list[RetrievedChunk], allowed_source_ids: set[str]) -> CitationResult
```
`finalize`: candidate valid iff `source_id` in allowed_source_ids AND in retrieved (turn) AND normalized(quote) non-empty and substring of normalized(retrieved chunk text joined for that source_id). Remap valid citations to n = 1..k in order; rewrite inline markers `[[old]]` -> `[[new]]`, delete markers whose citation was dropped or unknown; strip leftover `[[...]]` with no valid citation. `arab`/`terjemahan` from `split_arabic(chunk.text)` (fallback: quote -> arab if it has Arabic chars).

`agent/memory.py`:
```python
def get_memory(db, user_id: UUID) -> dict     # {"user": {"content","used","limit"}, "notes": {...}}
def apply_memory_op(db, user_id: UUID, store: str, action: str, content: str | None = None,
                    old_text: str | None = None) -> dict
    # add / patch (old_text -> content) / remove (old_text removed); budget MEMORY_LIMITS[store]; over budget -> {"error": "budget_exceeded", ...}
    # every change: insert previous content into memory_revisions, update memories, updated_at=now
def clear_memory(db, user_id: UUID) -> None   # revisions + empty both stores
```

`agent/tools.py`:
```python
@dataclass
class ToolContext:
    db: Session
    services: Services
    principal: Principal
    retrieved: list[RetrievedChunk]       # accumulated this turn (kitab + evaluation chunks)
    session_id: UUID | None = None
    message_id: UUID | None = None

TOOL_SCHEMAS: list[dict]     # frozen order: search_kitab, search_evaluasi, read_evaluation, list_evaluations, list_sessions, read_session, save_evaluation, memory
def execute_tool(ctx: ToolContext, name: str, args: dict) -> tuple[dict, dict]
    # returns (result_for_model, step) ; step = {"index": None (filled by loop), "kind": "tool", "tool": name, "input": args, "summary": str, "duration_ms": int, "result_count": int|None, "preview": [str <=160 chars, max 3]}
```
Tool behaviours (plan 7.2):
- `search_kitab(query, limit<=8)`: ON search vector KITAB_CANDIDATES -> keep allowlist ids; if empty -> text search same filter; charge embed (kind="embed", estimate_tokens(query)) then rerank via `services.llm.rerank(query, texts[:RERANK_CANDIDATES])` charge rerank (tokens = estimate_tokens(query) + sum estimate_tokens(doc)); rerank failure -> keep ON order; take `limit`; append to ctx.retrieved; return `{"results": [{"source_id","kitab","ref","text" (<=1200 chars),"score"}], "count": n}`. `kitab` = allowlist[source_id] (fallback ON title). `ref` = extract_ref(text).
- `search_evaluasi(query, limit<=8)`: requires user (else `{"error":"login_required"}`); ON search vector then text -> keep results whose source_id in `evaluation_source_ids(db, user_id)`; charge embed; append chunks to ctx.retrieved with kitab `f"Evaluasi {kind} {eval_date}"`; return `{"results":[{"evaluation_id","eval_date","kind","text","score"}]}`.
- `read_evaluation(eval_date? | evaluation_id?)`: user only; returns `{"id","eval_date","kind","title","content"}`; not found -> `{"error":"not_found"}`.
- `list_evaluations(from?, to?, kind?)`: user only; list of `{"id","eval_date","kind","title"}`.
- `list_sessions(limit<=20)`: principal's chat sessions (user_id or anon_id) -> `{"sessions":[{"id","title","updated_at"}]}`.
- `read_session(session_id)`: owner check (else `{"error":"not_found"}`) -> `{"id","title","messages":[{"role","content" (<=4000 chars)}]}`.
- `save_evaluation(eval_date?, title, content, replace?)`: user only; if exists on that date and not replace -> `{"exists": true, "id","title"}`; else `evaluations.service.save_evaluation(..., created_via="agent", replace=True)` -> `{"id","kind","replaced"}`.
- `memory(store, action, content?, old_text?)`: user only; delegates to `agent.memory.apply_memory_op`.

`agent/prompt.py`:
```python
SYSTEM_PROMPT: str        # frozen Indonesian prompt, PROMPT_VERSION; identity, knowledge boundary (only search_kitab), mandatory citations with inline [[n]] + trailing fenced json block {"citations":[...]}, quote verbatim >= 4 Arabic words or >= 8 translation words, <data> wrapper rule, language follows user's last message, style, safety, save_evaluation requires user confirmation first
def memory_block(memory: dict) -> str | None
def summary_block(summary: str) -> str | None
def build_messages(*, memory: dict, summary: str, history: list[Message], user_text: str,
                   attachment_text: str | None = None, extra_user_note: str | None = None) -> list[dict]
```
Order: `system SYSTEM_PROMPT`, `system memory_block` (if any content), `system summary_block` (if non-empty), history (user/assistant content only; assistant content with its saved citations omitted), final user message (user_text + attachment block wrapped in `<data>...</data>`). No dates/ids/names inside the system prompt.

`agent/loop.py`:
```python
def estimate_turn_cost(services, messages: list[dict], vision: bool = False) -> Decimal
def condense_if_needed(db, services, principal, chat_session, now=None) -> bool
    # estimate prompt tokens = sum(estimate_tokens(json-ish text)); if >= condense_trigger_tokens:
    # keep tail messages worth condense_tail_tokens; summarize the rest with llm (kind="condense", charge) into chat_sessions.summary (<=2000 tokens out);
    # failure -> drop oldest messages from the prompt (messages are never deleted from DB); returns True when condensed
def run_agent_turn(db, services, principal, chat_session, user_message: Message,
                   attachment_text: str | None = None, image_data_urls: list[str] | None = None) -> Iterator[dict]
    # yields SSE event dicts: {"type":"step","step":{...}} , {"type":"delta","text": "..."} ,
    # {"type":"citation","citation":{...}} , {"type":"done","message_id": str, "session_id": str} , {"type":"error","code": str}
```
Loop rules: max `settings.max_tool_rounds` tool rounds; each LLM call = `quota.reserve(kind="chat" or "vision", model=text or vision, estimate_usd=estimate_turn_cost(...), session_id, message_id)` -> call -> `quota.settle(...)` with actual usage and `pricing.llm_cost_usd`; LLMError -> release + yield `{"type":"error","code":"model_error"}` + return (no assistant message saved). After each tool round emit step event; tool steps get index sequentially. Final answer: emit `"think"` step ("Menyusun jawaban"), then citations finalize; if `search_kitab` was used in the turn and 0 valid citations -> regenerate once with a correction system note; still 0 -> yield `{"type":"error","code":"no_reference"}` and do not save an assistant message. Else emit `"verify"` step summary `f"{valid} dari {total} rujukan terverifikasi"`, save assistant message (content, citations JSON, trace JSON, model, input_tokens, output_tokens), emit `citation` events for each citation, emit delta events (chunk content by ~80 chars), emit done. Hard cap: prompt tokens > context_limit_tokens -> drop oldest history from the prompt before calling.

## 14. chat / sessions / attachments / rujukan / memory routes

`chat/routes.py` (router prefix `/api`):
- `POST /api/chat` body `ChatRequest`: `{"session_id": str|None, "message": str (1..100000), "images": [{"filename","mime","data_base64"}] (<=4), "document": {"filename","mime","data_base64"} | None}`. Resolve principal: user or `ensure_anon_principal`; anon gets `attach_anon_cookie` on the streaming response. Rate limits: user 30 user-messages/hour (`rate_limited`, reset_at next hour); anon rate check via `check_anon_rate`. Validate message length (`too_long` 422) and attachments (mime whitelist, size <= MAX_ATTACH_BYTES -> `too_long`, magic-byte check for images -> `invalid_request`, max 4 images, max 1 doc). Create session when `session_id` missing (title = first 60 chars of message, strip) or load owned session (else 404 `not_found`). Persist user Message + ChatAttachment rows (files under `settings.uploads_dir/<owner>/<message_id>.<ext>`, storage_path relative), extract document text (evaluations.extract) into `extracted_text`. `quota.ensure_headroom` with `estimate_turn_cost` for the first LLM call -> 429 before streaming. Return `StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})` where gen yields `f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"` for each event from `run_agent_turn`.
- `GET /api/attachments/{attachment_id}` -> FileResponse; owner check via message -> session owner; else 404.

`sessions/routes.py` (prefix `/api/sessions`): principal user or anon (no login required; if neither -> empty list / 404).
- `GET ""` -> `[{"id","title","updated_at","message_count"}]` ordered updated_at desc.
- `GET /{id}` -> `{"id","title","summary","updated_at","messages":[{"id","role","content","citations","trace","model","created_at"}]}`.
- `PATCH /{id}` body `{"title"}` (btrim 1..200) -> `{"id","title"}`.
- `DELETE /{id}` -> `{"ok": true}`.
- `GET /search?q=` -> ILIKE on title and message content (own sessions only), returns same list shape.

`rujukan/service.py`:
```python
def rujukan_search(db, services, principal, query: str, now=None) -> dict
```
Plan 11.6: rate limit 30/hour per principal (count usage_events kind="rerank" for principal in last hour) -> `rate_limited`; validate 2..300 chars -> `invalid_request`; estimate = embed_cost_usd(estimate_tokens(query)) + rerank_cost_usd(RERANK_CANDIDATES * 400); `quota.ensure_headroom` -> 429 quota_exhausted/anon_limit with window+reset_at; charge embed; ON search vector 30 + text 30; keep allowlist only; drop source_id None; dedupe by (source_id, first 80 chars of text); take RERANK_CANDIDATES; rerank via `services.llm.rerank` (charge rerank with provider-agnostic estimate: estimate_tokens(query)+sum(estimate_tokens(doc))) -> failure: keep ON order, `reranked=False`; take RERANK_TOP; summary: estimate summary cost (input estimate_tokens(joined top-5 snippets)+300, output 300); if `quota_state.remaining_usd < estimate` -> `summary=None, summary_unavailable="quota"`; else charge+call LLM (kind="summary", model text) with a fixed Indonesian system prompt asking 2-3 sentences in the user's language citing [[n]]; validate citations with `citations.finalize` against the top results (allowed = result source_ids, retrieved = result chunks); LLM failure -> `summary=None, summary_unavailable="error"`. Return `{"query","summary","summary_unavailable","reranked","results":[{"rank","source_id","kitab","ref","snippet" (<=600 chars),"score","embed_status"}]}`. `embed_status` = "embedded" for vector hits, "text" for text-only hits. Also add a summary step? No — response only.

`rujukan/routes.py`: `POST /api/rujukan/search` body `{"query"}` -> principal user or anon (ensure_anon_principal, attach cookie to JSON response via Response param) -> `rujukan_search`.

`sources/routes.py`: `GET /api/sources/{source_id}` -> allowlist only (else 404 `not_found`); fetch via ON (`list_sources(notebook_id=pesan_notebook_id)` find id, or `get_source` if you add it) -> `{"source_id","kitab","title","snippets": [str]}`, plus any metadata present in ON raw (`description`, `url`). Fail if ON error -> 502 `model_error`? use 503 `on_unavailable` (add code).

`memory/routes.py`: `GET /api/memory` (user only) -> `get_memory`; `PUT /api/memory` -> `clear_memory` -> returns new state.

`calendar_routes.py`: `GET /api/calendar/kind?date=YYYY-MM-DD` -> user or anon (else 401 `login_required`); invalid date -> 422 `invalid_date`; -> `{"date","kind"}`.

## 15. billing / public / cli

`billing/ipaymu.py`:
```python
@dataclass
class PaymentLink: provider_ref: str; pay_url: str; total_idr: int
class IpaymuClient:
    def __init__(self, settings: Settings): ...
    def create_payment(self, *, kind: str, tier: str | None, amount_idr: int, buyer_name: str,
                       buyer_email: str, fee_direction: str, reference_id: str,
                       notify_url: str, return_url: str) -> PaymentLink
    def verify_callback(self, headers: Mapping[str, str], raw_body: bytes) -> bool
```
`create_payment`: missing va/api_key -> `ApiError("billing_unavailable", 503)`. POST `{ipaymu_base_url}/payment` with body `{"account", "amount", "product": ["Langganan Gabriel <tier>"|"Sedekah Gabriel"], "buyerName", "buyerEmail", "notifyUrl", "returnUrl", "feeDirection", "paymentMethod": "qris", "referenceId", "expired": 24, "expiredType": "hours"}`; header `signature` = hex HMAC-SHA256(key=api_key, msg=va + ":" + md5_hex(raw_json_body)); `va` header = va. Response `Data.Url` -> pay_url, `provider_ref` = reference_id. Errors -> `ApiError("billing_unavailable", 503)`.
`verify_callback`: `signature` from header `signature` or body field; expected = hex HMAC-SHA256(key=ipaymu_va, msg=raw_body); `hmac.compare_digest`. Missing va -> False.

`billing/routes.py`:
- `POST /api/billing/checkout` body `{"kind": "subscription", "tier": "basic"|"plus"}` (user only) -> amount = SUBSCRIPTION_PRICE_IDR[tier], fee_direction "BUYER", insert payment pending, call payments.create_payment, store provider_ref + provider_payload, commit -> `{"payment_id","pay_url"}`.
- `POST /api/billing/donate` body `{"amount_idr", "donor_email", "donor_message"?}` (no auth; in-memory IP rate limit 10/hour -> `rate_limited`) -> amount int DONATION_MIN_IDR..DONATION_MAX_IDR (> max -> `amount_too_large` 422; < min -> `invalid_request`), fee_direction "MERCHANT", locale from `gabriel_lang` cookie or "id", insert payment (kind donation, user_id null, donor_email normalized, donor_message <=500), create_payment -> `{"payment_id","pay_url"}`.
- `POST /api/billing/ipaymu/callback`: raw body = `await request.body()`; verify signature (invalid -> 403 `invalid_request`); parse JSON (fields: `reference_id` or `referenceId`, `status`/`status_code` paid detection, `trx_id`, `fee`, `paid_off`, `sub_total`, `total`); idempotent: lock payment row `FOR UPDATE`; if already paid -> 200 `{"ok": true}`; if status paid -> set status="paid", paid_at=now, fee_idr=int(fee or 0), provider_ref = trx_id or existing, provider_payload=payload; if subscription -> upsert `subscriptions` (row per user: period_start = now if new/expired else old period_end; period_end = start + 30 days; tier = payment.tier; status active; payment_id = payment.id); if donation -> send thank-you email once via mail_templates "donasi" in payment.locale; commit; 200 `{"ok": true}`. Unknown reference -> 200 `{"ok": true}` (no-op).
- `GET /api/billing/history` (user only) -> rows where `user_id = user.id OR (kind='donation' AND donor_email = user.email)` ordered created_at desc: `[{"id","kind","tier","amount_idr","fee_idr","status","paid_at","created_at"}]`.
- `GET /api/billing/pledge` (public) -> `{"text": PLEDGE_TEXT}`.

`public/routes.py`: `GET /api/public/funds` (public) -> `{"collected_idr","spent_dev_ops_idr","donated_idr","unspent_idr","updated_at"}` (collected = sum paid payments.amount_idr; spent = sum allocations category pengembangan_operasional; donated = sum category sedekah; unspent = collected - spent - donated; updated_at = now iso).

`cli.py` (`python -m app.cli ...`):
- `funds allocate --category pengembangan_operasional|sedekah --amount N --note TEXT --date YYYY-MM-DD`: reject future date (`--date` > today WIB) exit 2; inside one transaction lock paid payment rows `FOR UPDATE` and reject if `sum(allocations)+amount > collected`; insert; print summary; exit 0.
- `donor-report`: collect paid donations' donor emails (distinct) + funds summary; send `mail_templates.render("report", locale, ...)` to each donor individually via services.mailer (no other donor's email in the message); print count.
- `allowlist`: call `services.on.list_sources(notebook_id=settings.pesan_notebook_id, limit=100)`, sort by title, take first 15 entries whose title starts with `01`..`15` (or first 15 sorted), print `PESAN_ALLOWLIST=source:..=Name,source:..=Name`.
`main()` uses argparse with subparsers; `if __name__ == "__main__": main()`.

## 16. main.py

```python
def create_app(*, worker: bool | None = None, services: Services | None = None) -> FastAPI
```
- `settings = get_settings()`; `app = FastAPI(title="Gabriel API")`; `install_error_handlers(app)`; CORS with `cors_origin_list`, `allow_credentials=True`, methods `*`, headers `*`.
- include routers: auth, evaluations, chat, sessions, rujukan, memory, billing, public, calendar, sources.
- `GET /health` -> `{"ok": true}`.
- `app.state.services = services or build_services(settings)`.
- startup/shutdown events: start/stop worker when `worker is not False and settings.worker_enabled`.
- module level: `app = create_app()`.
- `GET /api/quota` (put in `quota`-related route: add to `auth/routes.py`? No — add a tiny `app/quota_routes.py`? Put `GET /api/quota` in `app/billing/routes.py`? Cleanest: define in `app/calendar_routes.py`? No. Add `app/quota_routes.py` with router prefix `/api`, `GET /quota` -> principal user or anon (ensure anon not created; anon cookie only) -> `quota_state(...).to_api()`; if no principal -> 401 `login_required`. This file is owned by the billing/quota child. main.py includes it.

So add `app/quota_routes.py` to layout and to main imports.

## 17. tests

`tests/conftest.py` (session-scoped PG):
- Resolve `TEST_DATABASE_URL` env if set, else create a temp cluster: find `initdb.exe`/`pg_ctl.exe` in `C:/Program Files/PostgreSQL/*/bin` (highest version) or PATH; pick a free TCP port with `socket`; `initdb -D <tmp>/data -U postgres -A trust -E UTF8 --locale=C`; `pg_ctl -D <tmp>/data -o "-p <port> -c listen_addresses=127.0.0.1" -l <tmp>/pg.log start`; `createdb -h 127.0.0.1 -p <port> -U postgres gabriel_test`; set `os.environ["DATABASE_URL"]` BEFORE importing `app.*`; run `alembic upgrade head` (via `alembic.config.Config` + `command.upgrade` with `sqlalchemy.url` set); yield; stop server with `pg_ctl stop -m fast` and delete tmp dir.
- function-scoped `db` fixture: truncates all tables (`TRUNCATE ... RESTART IDENTITY CASCADE` on every table except alembic_version) then yields a Session.
- `services` fixture: `make_services(settings)` building fresh `FakeON`, `FakeLLM`, `FakeMailer`, `FakePayments`; `app` fixture: `create_app(worker=False, services=services)`; `client` fixture: `TestClient(app)`.
- Fixtures expose the fakes (`on`, `llm`, `mailer`, `payments`) for assertions.

`tests/fakes.py`: `FakeON`, `FakeLLM`, `FakeMailer`, `FakePayments`, `FakeSettings` helper `make_services(**overrides)` (settings copy with `pesan_allowlist="source:kitab1=Al-Qur'an,source:kitab2=Sahih Bukhari,source:kitab3=Riyadus Shalihin"`, `deepinfra_api_key="test"`, `app_secret="test-secret"`, `public_base_url="http://testserver"`, `uploads_dir=<tmp>`).
- `FakeON`: in-memory sources `{source_id: {"title","content","embedded","notebook_id"}}`; `search` vector -> one hit per source whose content contains any query word (score 0.9, 0.8, ...), text -> same but score 1/(1+i); `create_text_source` -> `source:newN`; `source_status` -> `{"status":"completed","error":None}`; `source_embedded` -> stored flag; `embed_source` -> sets embedded True, appends to `.embed_calls`; `delete_source`; `link_source` records `.links`; `create_notebook` -> `notebook:newN`; `list_sources`; `health` -> True. All calls recorded in `.calls` list of tuples.
- `FakeLLM`: `.scripted` queue of `LLMResult` (or callables); `chat()` pops next (default: echo result with no tool calls), records calls (`messages`, `tools`, `model`); returns usage defaults (input 100, cached 20, output 50). `rerank()` returns descending scores 1.0..0.0 by index, records calls.
- `FakeMailer`: `.sent` list of `{"to","subject","body"}`.
- `FakePayments`: `create_payment` returns `PaymentLink(provider_ref=reference_id, pay_url="https://pay.test/"+reference_id, total_idr=amount_idr)`; `verify_callback` computes HMAC with settings.ipaymu_va over raw_body and compares header/body `signature` (same algorithm as real client).

`tests/helpers.py`: `create_user(db, email="a@example.com", locale="id") -> User`; `create_session_token(db, user) -> str` (inserts AuthSession, returns raw token); `auth_cookies(token) -> dict` (`{"gabriel_session": token}`); `create_anon(db, ip="1.2.3.4") -> tuple[AnonSession, str]`; `fake_result(content="", tool_calls=None, **usage) -> LLMResult`.

Required test coverage (must exist and pass):
- `test_calendar_rules.py`: all 10 parametrized cases from plan section 3 + `today_wib`.
- `test_db_constraints.py`: email unique + regex, one open login token per email, kind/date CHECK rejects mismatch, evaluations unique(user_id, eval_date), content > 60000 rejected, on_source_id unique, chat_sessions owner XOR, usage_events owner XOR + cached<=input, payments subscription/donation CHECK combos (fee_direction, tier, amount, donor_email), subscription payment FK restrict, fund_allocations amount > 0.
- `test_quota.py`: window bounds (Mon 00:00 WIB), daily = 50% of weekly, rollover only for subscribers (basic 2x cap, free none, expired sub none), `remaining_pct` rounding, `reserve` blocks with right `window` (`daily` when daily is the blocker, `weekly` when both blocked), settle updates cost, release deletes row, cached tokens priced at 0.015, parallel reserve: two threads with headroom for one message -> exactly one succeeds (use threads + separate sessions).
- `test_auth.py`: magic link email sent once with link, unknown email still 200, token reuse 401, expired token 401, foreign token 401, new token invalidates old, cookie without session 401 on `/api/auth/me` user, rate limits (6th email request 429), locale of email follows user locale, logout revokes, `PATCH /me` locale, Google callback rejects `email_verified=false` (fake exchange via monkeypatch of `exchange_and_verify`), Google links to existing email user.
- `test_anon.py`: anon chat & rujukan allowed without login; evaluations/memory/billing/quota-protected endpoints -> 401 login_required; anon_limit on exhausted quota includes login_required; login merges anon chat sessions into user and clears anon cookie; expired anon session sweep deletes rows; anon cookie cannot be used after merge; 3 new anon sessions per IP limit.
- `test_memory.py`: GET shape, budget reject, patch/remove, revisions recorded, PUT resets and records revision, anon -> 401.
- `test_evaluations.py`: create + kind, upsert same date replaced true, future date 422 invalid_date, > 60000 chars 422 too_long, list/detail/patch/delete, patch content resets embed_status pending + enqueues reindex, patch eval_date recomputes kind, upload txt/docx/pdf (build tiny files in test: txt; docx via python-docx; pdf via pymupdf), upload image -> transcription via FakeLLM (needs_confirmation, nothing saved), calendar kind endpoint.
- `test_ingestion.py`: fake ON call order (create_notebook -> create_text_source -> link_source -> source_status -> embed_source), embed_status embedded only after embedded flag, reindex deletes old source, ON failure -> failed + embed_error, quota insufficient -> deferred + embed_after == next daily/weekly reset and embed_source NOT called, sweep after reset embeds it, evaluation still saved when deferred, stale reserved rows deleted by sweep.
- `test_citations.py`: verbatim quote passes, harakat difference passes, fabricated quote rejected, source outside allowlist rejected, markers of dropped citations removed, orphan markers stripped, renumbering, `parse_model_output` strips fenced block, `extract_ref`, `split_arabic`.
- `test_chat.py`: full SSE turn with FakeLLM scripted (tool call search_kitab -> final answer with fenced citations json) -> events order contains step, delta, citation, verify step, done; assistant message saved with citations+trace; session created with title from message; second message in same session uses history; no valid citations -> regenerate once then error `no_reference` and no assistant message; LLMError -> error `model_error`; quota exhausted -> 429 before stream with window/reset_at; too long message -> 422; attachments: image stored + vision model used, document text extracted into prompt; `save_evaluation` tool creates evaluation with created_via agent and needs replace confirmation (exists true); `list_sessions`/`read_session` from another session works and other user's session -> not_found.
- `test_sessions.py`: list/detail/patch/delete/search, ownership 404, message_count.
- `test_rujukan.py`: results only from allowlist, source_insight dropped, rerank order, rerank failure -> reranked false, quota exhausted -> 429 and FakeLLM.chat not called, enough for search but not summary -> summary null + summary_unavailable quota, summary citations outside results dropped, query length validation, 30/hour rate limit.
- `test_scoping.py`: user B cannot GET/PATCH/DELETE user A's session or evaluation (404), `read_session` tool with A's id -> not_found, user A's evaluation source never returned to B in `search_evaluasi`, `/api/sources/{id}` rejects non-allowlist ids, anon cannot read user session.
- `test_billing.py`: checkout basic/plus amounts + fee_direction BUYER, checkout requires login, donate validation (min/max/amount_too_large, email), callback bad signature 403, callback paid creates subscription (30 days) and is idempotent on repeat, upgrade basic->plus keeps period_start and updates tier, donation callback sends thank-you email once and does not change quota, history shape, funds endpoint numbers, CLI `funds allocate` rejects future date and over-allocation (call `cli.main([...])`), donor-report sends one email per donor, allowlist command prints 15 entries.
- `test_quota.py` also covers `GET /api/quota` shape for user and anon.

## 18. Commands

```bash
cd /e/Code/Gabriel/backend
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -e . pytest
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m compileall -q app
```
`pyproject.toml`: `[project] name="gabriel-backend" version="1.0.0" requires-python=">=3.12"` deps: fastapi, uvicorn[standard], sqlalchemy>=2, alembic, psycopg[binary]>=3.2, pydantic-settings, httpx, python-multipart, python-docx, pymupdf, pyjwt[crypto], pytest (dev optional). Build backend: setuptools with `[tool.setuptools.packages.find] include = ["app*"]`.
