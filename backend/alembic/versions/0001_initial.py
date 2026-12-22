"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-12-22
"""
from __future__ import annotations

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    for statement in _STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    # Indexes fall with their tables; drop tables in reverse dependency order.
    for table in reversed(_TABLES):
        op.execute(f"drop table if exists {table} cascade")


_TABLES = [
    "users",
    "login_tokens",
    "sessions",
    "on_notebooks",
    "evaluations",
    "anon_sessions",
    "chat_sessions",
    "messages",
    "chat_attachments",
    "memories",
    "memory_revisions",
    "usage_events",
    "payments",
    "subscriptions",
    "fund_allocations",
    "jobs",
]

_STATEMENTS = [
    "create extension if not exists citext;",
    "create extension if not exists pgcrypto;",
    # --- users ---
    """
    create table users (
      id uuid primary key default gen_random_uuid(),
      email citext not null unique
        check (char_length(email) between 3 and 254 and email ~ '^[^@[:space:]]+@[^@[:space:]]+\\.[^@[:space:]]+$'),
      email_verified_at timestamptz,
      google_sub text unique check (google_sub is null or char_length(google_sub) between 1 and 255),
      locale text not null default 'id' check (locale in ('id','en','zh','ar')),
      created_at timestamptz not null default now()
    );
    """,
    # --- login_tokens ---
    """
    create table login_tokens (
      id uuid primary key default gen_random_uuid(),
      email citext not null
        check (char_length(email) between 3 and 254 and email ~ '^[^@[:space:]]+@[^@[:space:]]+\\.[^@[:space:]]+$'),
      token_hash text not null unique check (char_length(token_hash) = 64),
      expires_at timestamptz not null,
      used_at timestamptz,
      ip inet,
      user_agent text check (user_agent is null or char_length(user_agent) <= 500),
      created_at timestamptz not null default now(),
      check (expires_at > created_at)
    );
    """,
    "create unique index login_tokens_one_open_per_email on login_tokens(email) where used_at is null;",
    "create index login_tokens_rate on login_tokens(email, created_at desc);",
    "create index login_tokens_ip_rate on login_tokens(ip, created_at desc);",
    # --- sessions ---
    """
    create table sessions (
      id uuid primary key default gen_random_uuid(),
      user_id uuid not null references users(id) on delete cascade,
      token_hash text not null unique check (char_length(token_hash) = 64),
      expires_at timestamptz not null,
      revoked_at timestamptz,
      last_seen_at timestamptz,
      created_at timestamptz not null default now(),
      check (expires_at > created_at)
    );
    """,
    "create index sessions_user on sessions(user_id);",
    # --- on_notebooks ---
    """
    create table on_notebooks (
      user_id uuid primary key references users(id) on delete cascade,
      on_notebook_id text not null unique check (on_notebook_id like 'notebook:%'),
      created_at timestamptz not null default now()
    );
    """,
    # --- evaluations ---
    """
    create table evaluations (
      id uuid primary key default gen_random_uuid(),
      user_id uuid not null references users(id) on delete cascade,
      eval_date date not null,
      kind text not null check (kind in ('harian','mingguan','bulanan','tahunan')),
      title text not null check (char_length(btrim(title)) between 1 and 200),
      content text not null check (char_length(content) between 1 and 60000),
      created_via text not null default 'page' check (created_via in ('page','upload','agent')),
      on_source_id text unique check (on_source_id is null or on_source_id like 'source:%'),
      embed_status text not null default 'pending' check (embed_status in ('pending','deferred','embedded','failed')),
      embed_after timestamptz,
      embed_error text,
      created_at timestamptz not null default now(),
      updated_at timestamptz not null default now(),
      unique (user_id, eval_date),
      check ((embed_status = 'failed') = (embed_error is not null)),
      check (embed_status <> 'deferred' or embed_after is not null),
      check (
        (kind = 'tahunan'  and extract(month from eval_date) = 12 and extract(day from eval_date) = 31) or
        (kind = 'bulanan'  and extract(month from eval_date) <> 12 and extract(day from (eval_date + 1)) = 1) or
        (kind = 'mingguan' and extract(dow from eval_date) = 0 and extract(day from (eval_date + 1)) <> 1) or
        (kind = 'harian'   and extract(dow from eval_date) <> 0 and extract(day from (eval_date + 1)) <> 1)
      )
    );
    """,
    "create index evaluations_user_date on evaluations(user_id, eval_date desc);",
    "create index evaluations_deferred on evaluations(embed_after) where embed_status = 'deferred';",
    # --- anon_sessions ---
    """
    create table anon_sessions (
      id uuid primary key default gen_random_uuid(),
      token_hash text not null unique check (char_length(token_hash) = 64),
      ip inet,
      user_agent text check (user_agent is null or char_length(user_agent) <= 500),
      created_at timestamptz not null default now(),
      last_seen_at timestamptz not null default now(),
      expires_at timestamptz not null,
      merged_into_user_id uuid references users(id) on delete set null,
      merged_at timestamptz,
      check (expires_at > created_at),
      check ((merged_into_user_id is null) = (merged_at is null))
    );
    """,
    "create index anon_sessions_ip on anon_sessions(ip, created_at desc);",
    "create index anon_sessions_expiry on anon_sessions(expires_at);",
    # --- chat_sessions ---
    """
    create table chat_sessions (
      id uuid primary key default gen_random_uuid(),
      user_id uuid references users(id) on delete cascade,
      anon_id uuid references anon_sessions(id) on delete cascade,
      title text not null default 'Percakapan baru' check (char_length(btrim(title)) between 1 and 200),
      summary text not null default '' check (char_length(summary) <= 20000),
      created_at timestamptz not null default now(),
      updated_at timestamptz not null default now(),
      check ((user_id is not null) <> (anon_id is not null))
    );
    """,
    "create index chat_sessions_user on chat_sessions(user_id, updated_at desc);",
    "create index chat_sessions_anon on chat_sessions(anon_id, updated_at desc);",
    # --- messages ---
    """
    create table messages (
      id uuid primary key default gen_random_uuid(),
      session_id uuid not null references chat_sessions(id) on delete cascade,
      role text not null check (role in ('user','assistant')),
      content text not null check (char_length(content) between 1 and 100000),
      citations jsonb not null default '[]'::jsonb check (jsonb_typeof(citations) = 'array'),
      trace jsonb not null default '[]'::jsonb check (jsonb_typeof(trace) = 'array'),
      model text,
      input_tokens integer check (input_tokens is null or input_tokens >= 0),
      output_tokens integer check (output_tokens is null or output_tokens >= 0),
      created_at timestamptz not null default now()
    );
    """,
    "create index messages_session on messages(session_id, created_at);",
    # --- chat_attachments ---
    """
    create table chat_attachments (
      id uuid primary key default gen_random_uuid(),
      message_id uuid not null references messages(id) on delete cascade,
      kind text not null check (kind in ('image','document')),
      filename text not null check (char_length(btrim(filename)) between 1 and 255),
      mime text not null check (mime in (
        'image/jpeg','image/png','image/webp',
        'text/plain','text/markdown','application/pdf',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document')),
      size_bytes integer not null check (size_bytes between 1 and 5242880),
      storage_path text not null unique,
      extracted_text text check (extracted_text is null or char_length(extracted_text) <= 60000),
      created_at timestamptz not null default now()
    );
    """,
    "create index chat_attachments_message on chat_attachments(message_id);",
    # --- memories ---
    """
    create table memories (
      user_id uuid not null references users(id) on delete cascade,
      store text not null check (store in ('user','notes')),
      content text not null default '' check (char_length(content) <= 2000),
      updated_at timestamptz not null default now(),
      primary key (user_id, store)
    );
    """,
    # --- memory_revisions ---
    """
    create table memory_revisions (
      id bigserial primary key,
      user_id uuid not null references users(id) on delete cascade,
      store text not null check (store in ('user','notes')),
      content text not null,
      replaced_at timestamptz not null default now()
    );
    """,
    "create index memory_revisions_user on memory_revisions(user_id, store, replaced_at desc);",
    # --- usage_events ---
    """
    create table usage_events (
      id bigserial primary key,
      user_id uuid references users(id) on delete cascade,
      anon_id uuid references anon_sessions(id) on delete cascade,
      session_id uuid references chat_sessions(id) on delete set null,
      message_id uuid references messages(id) on delete set null,
      model text not null,
      kind text not null check (kind in ('chat','condense','vision','title','transcribe','summary','embed','rerank')),
      input_tokens integer not null default 0 check (input_tokens >= 0),
      cached_tokens integer not null default 0 check (cached_tokens >= 0),
      output_tokens integer not null default 0 check (output_tokens >= 0),
      images integer not null default 0 check (images between 0 and 4),
      cost_usd numeric(12,6) not null default 0 check (cost_usd >= 0),
      usd_idr_rate numeric(10,2) not null default 18500 check (usd_idr_rate > 0),
      status text not null default 'reserved' check (status in ('reserved','settled')),
      created_at timestamptz not null default now(),
      check (cached_tokens <= input_tokens),
      check ((user_id is not null) <> (anon_id is not null))
    );
    """,
    "create index usage_events_user_time on usage_events(user_id, created_at);",
    "create index usage_events_anon_time on usage_events(anon_id, created_at);",
    "create index usage_events_reserved on usage_events(status) where status = 'reserved';",
    # --- payments ---
    """
    create table payments (
      id uuid primary key default gen_random_uuid(),
      user_id uuid references users(id) on delete set null,
      kind text not null check (kind in ('subscription','donation')),
      tier text check (tier in ('basic','plus')),
      amount_idr integer not null check (amount_idr between 1000 and 5000000),
      donor_email citext check (donor_email is null or donor_email ~ '^[^@[:space:]]+@[^@[:space:]]+\\.[^@[:space:]]+$'),
      donor_message text check (donor_message is null or char_length(donor_message) <= 500),
      provider text not null default 'ipaymu' check (provider in ('ipaymu')),
      locale text not null default 'id' check (locale in ('id','en','zh','ar')),
      fee_direction text not null check (fee_direction in ('BUYER','MERCHANT')),
      provider_ref text unique,
      provider_payload jsonb,
      fee_idr integer not null default 0 check (fee_idr >= 0),
      status text not null default 'pending' check (status in ('pending','paid','failed','expired')),
      paid_at timestamptz,
      created_at timestamptz not null default now(),
      check (kind <> 'subscription' or (user_id is not null and donor_email is null and donor_message is null and fee_direction = 'BUYER' and ((tier = 'basic' and amount_idr = 25000) or (tier = 'plus' and amount_idr = 49000)))),
      check (kind <> 'donation' or (donor_email is not null and user_id is null and fee_direction = 'MERCHANT' and tier is null)),
      check (status <> 'paid' or (paid_at is not null and provider_ref is not null)),
      check (status <> 'pending' or paid_at is null)
    );
    """,
    "create index payments_user on payments(user_id, created_at desc);",
    "create index payments_donor on payments(donor_email) where kind = 'donation';",
    "create index payments_pending on payments(status) where status = 'pending';",
    # --- subscriptions ---
    """
    create table subscriptions (
      user_id uuid primary key references users(id) on delete cascade,
      payment_id uuid not null unique references payments(id) on delete restrict,
      tier text not null check (tier in ('basic','plus')),
      period_start timestamptz not null,
      period_end timestamptz not null,
      status text not null check (status in ('active','expired')),
      created_at timestamptz not null default now(),
      check (period_end > period_start)
    );
    """,
    # --- fund_allocations ---
    """
    create table fund_allocations (
      id bigserial primary key,
      category text not null check (category in ('pengembangan_operasional','sedekah')),
      amount_idr integer not null check (amount_idr > 0),
      note text not null check (char_length(btrim(note)) between 1 and 500),
      occurred_on date not null,
      created_at timestamptz not null default now()
    );
    """,
    # --- jobs ---
    """
    create table jobs (
      id bigserial primary key,
      kind text not null check (kind in ('ingest_evaluation','reindex_evaluation','delete_on_source')),
      payload jsonb not null,
      status text not null default 'queued' check (status in ('queued','running','done','failed')),
      attempts integer not null default 0 check (attempts >= 0),
      run_after timestamptz not null default now(),
      last_error text,
      created_at timestamptz not null default now(),
      updated_at timestamptz not null default now()
    );
    """,
    "create index jobs_ready on jobs(status, run_after) where status = 'queued';",
]