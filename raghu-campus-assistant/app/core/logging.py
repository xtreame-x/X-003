from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from app.core.privacy import redact_pii


class ZeroPIIFormatter(logging.Formatter):
    """Formats logs cleanly and redacts accidental PII patterns."""

    def __init__(self, json_mode: bool = False) -> None:
        super().__init__()
        self.json_mode = json_mode

    def format(self, record: logging.LogRecord) -> str:
        safe_msg = redact_pii(record.getMessage())
        if self.json_mode:
            payload: dict[str, Any] = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": safe_msg,
            }
            if record.exc_info:
                payload["exception"] = redact_pii(self.formatException(record.exc_info))
            return json.dumps(payload, ensure_ascii=False)
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        base = f"{ts} [{record.levelname}] {record.name}: {safe_msg}"
        if record.exc_info:
            base += "\n" + redact_pii(self.formatException(record.exc_info))
        return base


def configure_logging(level: str = "INFO", json_mode: bool = False) -> None:
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    root.handlers.clear()

    handler = logging.StreamHandler()
    handler.setFormatter(ZeroPIIFormatter(json_mode=json_mode))
    root.addHandler(handler)
