from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy.orm import Session, sessionmaker

from app.db.models import DailyQueryMetric, utcnow

logger = logging.getLogger(__name__)


class BufferedMetricsAggregator:
    """Buffers zero-PII daily aggregate counts in memory to avoid SQLite write contention.

    Under sudden bursts of student requests (e.g., exam timetable release),
    counters increment in O(1) memory instead of issuing a synchronous DB write
    transaction on every single chat request.
    """

    def __init__(self, flush_interval_seconds: float = 10.0) -> None:
        self._lock = threading.Lock()
        self._pending: dict[str, dict[str, int]] = defaultdict(
            lambda: {"total": 0, "grounded": 0, "fallback": 0, "pii": 0}
        )
        self._flush_interval = flush_interval_seconds
        self._last_flush = time.monotonic()

    def record(
        self,
        *,
        grounded: bool = False,
        fallback: bool = False,
        pii_blocked: bool = False,
        session_factory: sessionmaker[Session] | None = None,
    ) -> None:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        should_flush = False
        with self._lock:
            bucket = self._pending[today]
            bucket["total"] += 1
            if grounded:
                bucket["grounded"] += 1
            if fallback:
                bucket["fallback"] += 1
            if pii_blocked:
                bucket["pii"] += 1
            if session_factory is not None and (time.monotonic() - self._last_flush) >= self._flush_interval:
                should_flush = True

        if should_flush and session_factory is not None:
            self.flush_with_factory(session_factory)

    def flush(self, db: Session) -> None:
        with self._lock:
            if not self._pending:
                self._last_flush = time.monotonic()
                return
            snapshot = {k: dict(v) for k, v in self._pending.items()}
            self._pending.clear()
            self._last_flush = time.monotonic()

        try:
            now = utcnow()
            for day, counts in snapshot.items():
                row = db.get(DailyQueryMetric, day)
                if row is None:
                    row = DailyQueryMetric(
                        metric_date=day,
                        total_queries=counts["total"],
                        grounded_answers=counts["grounded"],
                        office_fallbacks=counts["fallback"],
                        pii_blocked=counts["pii"],
                        updated_at=now,
                    )
                    db.add(row)
                else:
                    row.total_queries += counts["total"]
                    row.grounded_answers += counts["grounded"]
                    row.office_fallbacks += counts["fallback"]
                    row.pii_blocked += counts["pii"]
                    row.updated_at = now
            db.commit()
        except Exception as exc:
            db.rollback()
            # Re-queue failed snapshot so aggregate metrics aren't dropped on transient locks
            with self._lock:
                for day, counts in snapshot.items():
                    bucket = self._pending[day]
                    for k, v in counts.items():
                        bucket[k] += v
            logger.warning("Deferred aggregate metric flush (%s).", type(exc).__name__)

    def flush_with_factory(self, session_factory: sessionmaker[Session]) -> None:
        db = session_factory()
        try:
            self.flush(db)
        finally:
            db.close()
