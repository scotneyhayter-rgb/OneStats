"""Standalone process entrypoint for the background worker.

In the single-image deployment the web process also ran the in-process Research/Scheduler/Cricsheet
worker (see ``onestats.main`` lifespan). That worker does CPU- and I/O-heavy work (Cricsheet imports,
research steps); under Python's GIL a busy worker thread blocks the web request handlers on the same
instance, so pages stall. Running the worker as its OWN process (e.g. a Render Background Worker,
same image, ``ONESTATS_PROCESS_ROLE=worker``) keeps that work off the web instance.

Run with::

    python -m onestats.worker_main

The web service must then set ``ONESTATS_RESEARCH_WORKER=0`` so the background loop runs in exactly
one place (this process). This process serves no HTTP and never runs migrations — the web service
owns migrations on boot.
"""
from __future__ import annotations

import os
import signal
import threading

from onestats.core.config import get_settings
from onestats.core.logging import configure_logging, get_logger
from onestats.db.session import get_engine
from onestats.domain.research import worker as research_worker


def main() -> int:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    log = get_logger("onestats.worker")

    if not settings.db_configured:
        log.error("Background worker requires a database (set ONESTATS_DB_* or ONESTATS_DB_URL). Exiting.")
        return 1
    engine = get_engine(settings)
    if engine is None:
        log.error("Background worker could not create a database engine. Exiting.")
        return 1

    # This process IS the worker, so run it regardless of ONESTATS_RESEARCH_WORKER (that flag exists to
    # switch the loop OFF inside the web process once a dedicated worker like this one is running).
    os.environ["ONESTATS_RESEARCH_WORKER"] = "1"
    research_worker.start_worker(engine, settings)
    log.info("OneStats background worker running (research + scheduler + cricsheet).")

    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            signal.signal(sig, lambda *_: stop.set())
        except ValueError:  # pragma: no cover - only if not on the main thread
            pass
    stop.wait()

    log.info("Background worker received stop signal; shutting down…")
    research_worker.stop_worker()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
