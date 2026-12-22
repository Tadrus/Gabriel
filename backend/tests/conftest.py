"""Session-scoped PostgreSQL test harness.

Resolves ``TEST_DATABASE_URL`` if set, else starts a temporary Postgres cluster
on a dynamically-chosen free port in a temp dir. Sets ``DATABASE_URL`` in the
environment BEFORE any ``app.*`` import so the engine is built against the test
database, runs ``alembic upgrade head`` once per session, truncates all tables
before each test, and tears the cluster down at session end.
"""
from __future__ import annotations

import os
import pathlib
import shutil
import socket
import subprocess
import tempfile
import time

import pytest

BACKEND_DIR = pathlib.Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# Cluster bootstrap (module import time, before test modules import app.*)
# ---------------------------------------------------------------------------
_PG_CLEANUP = None

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")


def _find_bin_dir() -> str:
    base = r"C:/Program Files/PostgreSQL"
    candidates: list[str] = []
    if os.path.isdir(base):
        for entry in sorted(os.listdir(base), reverse=True):
            bindir = os.path.join(base, entry, "bin")
            if os.path.isdir(bindir):
                candidates.append(bindir)
    for path in os.environ.get("PATH", "").split(os.pathsep):
        if path and os.path.isdir(path):
            candidates.append(path)
    for bindir in candidates:
        if os.path.exists(os.path.join(bindir, "initdb.exe")):
            return bindir
    raise RuntimeError("PostgreSQL initdb.exe not found")


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _start_cluster() -> tuple[str, tuple]:
    bindir = _find_bin_dir()
    port = _free_port()
    tmp = tempfile.mkdtemp(prefix="gabriel_pg_")
    data = os.path.join(tmp, "data")
    log = os.path.join(tmp, "pg.log")
    env = dict(os.environ, PGCONNECT_TIMEOUT="15")
    subprocess.run(
        [os.path.join(bindir, "initdb.exe"), "-D", data, "-U", "postgres",
         "-A", "trust", "-E", "UTF8", "--locale=C"],
        check=True, capture_output=True, env=env, timeout=180,
    )
    # Minimal memory footprint: this machine is often under physical-RAM
    # pressure from concurrent work, and large default shared_buffers/worker
    # counts make Windows backend spawns fail with 0xC0000142.
    server_opts = (
        f"-p {port} -c listen_addresses=127.0.0.1 "
        "-c shared_buffers=32MB -c max_connections=10 -c autovacuum=off "
        "-c max_wal_senders=0 -c max_prepared_transactions=0 "
        "-c max_parallel_workers=0 -c max_parallel_workers_per_gather=0 "
        "-c max_parallel_maintenance_workers=0 -c max_worker_processes=2"
    )
    # pg_ctl start can hang on Windows even after the server is ready; treat a
    # timeout as "maybe started" and let the DB-creation retry below verify.
    try:
        subprocess.run(
            [os.path.join(bindir, "pg_ctl.exe"), "-D", data, "-o", server_opts,
             "-l", log, "start"],
            check=True, capture_output=True, env=env, timeout=90,
        )
    except subprocess.TimeoutExpired:
        pass
    # Backend spawns can transiently fail/hang under memory pressure; retry.
    # Use psql -c (reliable one-shot) rather than createdb.
    psql = [os.path.join(bindir, "psql.exe"), "-h", "127.0.0.1",
            "-p", str(port), "-U", "postgres", "-d", "postgres",
            "-tAc", "create database gabriel_test;"]
    # A successful create takes <2s; anything slower is a hung backend spawn.
    # Use a short per-attempt timeout and many attempts so we catch a working
    # window (backend spawns fail intermittently under memory pressure).
    last_exc: Exception | None = None
    for attempt in range(12):
        try:
            subprocess.run(psql, check=True, capture_output=True, env=env, timeout=20)
            break
        except subprocess.SubprocessError as exc:  # includes timeout
            last_exc = exc
            time.sleep(2)
    else:
        raise RuntimeError(f"could not create gabriel_test database: {last_exc}")
    url = f"postgresql+psycopg://postgres@127.0.0.1:{port}/gabriel_test?connect_timeout=15"
    return url, (bindir, data, tmp, port)


_SHARED_URL_FILE = BACKEND_DIR / ".test_db_url"
_DB_NAME: str | None = None


def _shared_base_url() -> str | None:
    if TEST_DATABASE_URL:
        return TEST_DATABASE_URL
    if _SHARED_URL_FILE.exists():
        value = _SHARED_URL_FILE.read_text(encoding="utf-8").strip()
        return value or None
    return None


def _derive_db(base_url: str) -> str:
    """Create a fresh database for this pytest process on the shared server.

    Two pytest runs (e.g. parallel agents) never share tables this way.
    """
    from sqlalchemy import create_engine, pool, text
    from sqlalchemy.engine import make_url

    url = make_url(base_url)
    dbname = f"{url.database or 'gabriel_test'}_{os.getpid()}"
    admin = create_engine(
        url.set(database="postgres"), isolation_level="AUTOCOMMIT", poolclass=pool.NullPool
    )
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{dbname}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{dbname}"'))
    admin.dispose()
    global _DB_NAME
    _DB_NAME = dbname
    return url.set(database=dbname).render_as_string(hide_password=False)


_base_url = _shared_base_url()
if _base_url:
    os.environ["DATABASE_URL"] = _derive_db(_base_url)
else:
    _url, _PG_CLEANUP = _start_cluster()
    os.environ["DATABASE_URL"] = _url


def _stop_cluster() -> None:
    if _DB_NAME is not None:
        try:
            from sqlalchemy import create_engine, pool, text
            from sqlalchemy.engine import make_url

            url = make_url(os.environ["DATABASE_URL"])
            admin = create_engine(
                url.set(database="postgres"), isolation_level="AUTOCOMMIT", poolclass=pool.NullPool
            )
            with admin.connect() as conn:
                conn.execute(text(f'DROP DATABASE IF EXISTS "{_DB_NAME}" WITH (FORCE)'))
            admin.dispose()
        except Exception:
            pass
    if _PG_CLEANUP is None:
        return
    bindir, data, tmp, port = _PG_CLEANUP
    try:
        subprocess.run(
            [os.path.join(bindir, "pg_ctl.exe"), "-D", data, "stop", "-m", "fast"],
            check=False, capture_output=True, timeout=60,
        )
    except subprocess.SubprocessError:
        pass
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session", autouse=True)
def _db_schema():
    """Import app.db (builds engine against DATABASE_URL) and migrate to head."""
    from alembic import command
    from alembic.config import Config

    import app.db  # noqa: F401

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", os.environ["DATABASE_URL"])
    last_exc: Exception | None = None
    for _ in range(5):
        try:
            command.upgrade(cfg, "head")
            break
        except Exception as exc:  # backend spawn may have hung mid-migration
            last_exc = exc
            time.sleep(3)
    else:
        raise RuntimeError(f"alembic upgrade failed: {last_exc}")
    yield
    _stop_cluster()


@pytest.fixture()
def db(_db_schema):
    from sqlalchemy import text

    from app.db import SessionLocal
    from app.models import Base

    session = SessionLocal()
    try:
        tables = [t for t in Base.metadata.tables if t != "alembic_version"]
        session.execute(
            text(f"TRUNCATE TABLE {', '.join(tables)} RESTART IDENTITY CASCADE")
        )
        session.commit()
        yield session
    finally:
        session.close()


@pytest.fixture()
def services(_db_schema):
    from tests.fakes import make_services

    return make_services()


@pytest.fixture()
def app(services):
    from app.main import create_app

    return create_app(worker=False, services=services)


@pytest.fixture()
def client(app):
    from fastapi.testclient import TestClient

    return TestClient(app)


@pytest.fixture()
def on(services):
    return services.on


@pytest.fixture()
def llm(services):
    return services.llm


@pytest.fixture()
def mailer(services):
    return services.mailer


@pytest.fixture()
def payments(services):
    return services.payments