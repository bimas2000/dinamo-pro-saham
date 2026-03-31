"""
Background task scheduler for DINAMO Pro.
Manages different refresh intervals per data type.
"""
import threading
import time
import logging
import os

logger = logging.getLogger(__name__)

_scheduler_started = False
_scheduler_lock = threading.Lock()


class BackgroundScheduler:
    def __init__(self):
        self._tasks = []
        self._threads = []
        self._stop_event = threading.Event()

    def add_task(self, name: str, fn, interval_seconds: int):
        self._tasks.append((name, fn, interval_seconds))

    def _run_task(self, name: str, fn, interval: int):
        logger.info("Scheduler: task '%s' starting (interval=%ds)", name, interval)
        while not self._stop_event.is_set():
            try:
                fn()
            except Exception as e:
                logger.error("Scheduler task '%s' error: %s", name, e)
            self._stop_event.wait(interval)

    def start(self):
        for name, fn, interval in self._tasks:
            t = threading.Thread(
                target=self._run_task,
                args=(name, fn, interval),
                daemon=True,
                name=f"sched-{name}"
            )
            t.start()
            self._threads.append(t)
        logger.info("Scheduler: %d tasks running", len(self._tasks))

    def stop(self):
        self._stop_event.set()


def init_scheduler(app_cache, app_db):
    """
    Initialize and start all background tasks.
    Call once at app startup (not per-request).
    """
    global _scheduler_started
    with _scheduler_lock:
        if _scheduler_started:
            return
        _scheduler_started = True

    from config import SAHAM_IHSG, REFRESH_KOMODITAS_SECONDS, REFRESH_FRED_SECONDS
    from data_sources.commodities import fetch_all_commodities
    from data_sources.fred_source import fetch_all_macro
    from data_sources.rss_feeds import fetch_all_news
    from data_sources.twelvedata_ws import TwelveDataWebSocket

    all_tickers = [t for tickers in SAHAM_IHSG.values() for t in tickers]

    # --- WebSocket for real-time prices ---
    ws_client = TwelveDataWebSocket(all_tickers, app_cache)
    ws_client.start()

    # --- Periodic tasks ---
    scheduler = BackgroundScheduler()

    def refresh_commodities():
        data = fetch_all_commodities()
        if data:
            app_cache.set('komoditas', data, ttl_seconds=REFRESH_KOMODITAS_SECONDS + 30)
            logger.debug("Commodities refreshed: %d items", len(data))

    def refresh_macro():
        data = fetch_all_macro()
        if data:
            app_cache.set('macro_fred', data, ttl_seconds=REFRESH_FRED_SECONDS + 60)
            logger.debug("Macro (FRED) refreshed: %s", list(data.keys()))

    def refresh_news():
        news = fetch_all_news()
        if news:
            app_cache.set('berita', news, ttl_seconds=300)
            logger.debug("News refreshed: %d articles", len(news))

    scheduler.add_task('commodities', refresh_commodities, REFRESH_KOMODITAS_SECONDS)
    scheduler.add_task('macro_fred',  refresh_macro,        REFRESH_FRED_SECONDS)
    scheduler.add_task('news',        refresh_news,         300)

    # Run initial fetch immediately in background
    for name, fn, _ in [('commodities', refresh_commodities, None),
                         ('macro_fred',   refresh_macro, None),
                         ('news',         refresh_news, None)]:
        t = threading.Thread(target=fn, daemon=True, name=f"init-{name}")
        t.start()

    scheduler.start()
    logger.info("All background tasks initialized")
    return scheduler
