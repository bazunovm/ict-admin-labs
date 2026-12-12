import json
import logging
import sys
from datetime import datetime, timezone

from opentelemetry import trace


class JSONFormatter(logging.Formatter):
    def format(self, record):
        span_context = trace.get_current_span().get_span_context()

        trace_id = None
        if span_context.is_valid:
            trace_id = format(span_context.trace_id, "032x")

        log_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "trace_id": trace_id,
        }

        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_entry, ensure_ascii=False)


def setup_logging():
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JSONFormatter())

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
