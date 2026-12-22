"""Background worker: a daemon thread draining jobs and running sweeps.

Polls ``process_next_job`` every ``worker_poll_seconds`` and runs ``sweep``
every ``worker_sweep_seconds``. Exceptions are logged, never fatal. A stop
event lives on ``app.state.worker_stop``; ``stop_worker`` signals it.
"""
from __future__ import annotations

import logging
import threading
import time

from app.db import SessionLocal
from app.ingestion import process_next_job, sweep

logger = logging.getLogger(__name__)


def start_worker(app) -> None:
    event = getattr(app.state, "worker_stop", None)
    if event is None:
        event = threading.Event()
        app.state.worker_stop = event
    if getattr(app.state, "worker_thread", None) is not None:
        return
    thread = threading.Thread(
        target=_worker_loop, args=(app,), name="gabriel-worker", daemon=True
    )
    app.state.worker_thread = thread
    thread.start()


def stop_worker(app) -> None:
    event = getattr(app.state, "worker_stop", None)
    if event is not None:
        event.set()


def _worker_loop(app) -> None:
    stop = app.state.worker_stop
    services = app.state.services
    settings = services.settings
    poll = max(settings.worker_poll_seconds, 0.1)
    sweep_interval = max(settings.worker_sweep_seconds, 1.0)
    next_sweep = time.monotonic() + sweep_interval

    while not stop.wait(poll):
        try:
            db = SessionLocal()
            try:
                process_next_job(db, services)
                if time.monotonic() >= next_sweep:
                    sweep(db, services)
                    next_sweep = time.monotonic() + sweep_interval
            finally:
                db.close()
        except Exception:  # noqa: BLE001 - worker thread must never die
            logger.exception("worker iteration failed")