import copy
import logging
from typing import Any, Literal, Mapping

from ..Formatters.SparkBaseFormatter import SparkBaseFormatter
from ..Types.Options import TracebackOptions


def _single_line(text: str) -> str:
    """Flatten a text to one line for a JSON field value."""
    return text.replace("\n", " ").replace("\r", " ").strip()


class SparkJsonFormatter(SparkBaseFormatter):
    """
    JSON formatter that enforces a strict single-line-per-record invariant.

    Delegates serialisation to ``pythonjsonlogger.json.JsonFormatter`` (lazy
    import inside ``__init__``). Before serialising, exc_info and exc_text are
    collapsed or cleared according to the traceback policy, and internal
    LogSpark attributes (``spark``, ``_spark_exc``) are stripped so they never
    appear in JSON output.

    Raises ``ImportError`` at construction time when python-json-logger is absent
    (caught and re-raised as ``MissingDependencyException`` by ``SparkJsonHandler``).
    """

    def __init__(
        self,
        fmt: str | None = None,
        datefmt: str | None = None,
        style: Literal["%", "{", "$"] = "%",
        validate: bool = True,
        *,
        defaults: Mapping[str, Any] | None = None,
        tb_policy: TracebackOptions | None = None,
        **kwargs,
    ):
        """Initialize with the json-logger backend; multiline is always False for JSON output."""
        super().__init__(
            fmt, datefmt, style, validate, defaults=defaults, tb_policy=tb_policy, multiline=False
        )

        from pythonjsonlogger.json import JsonFormatter

        kwargs.setdefault("json_ensure_ascii", False)
        self._json_formatter = JsonFormatter(
            fmt=fmt, datefmt=datefmt, style=style, validate=validate, defaults=defaults, **kwargs
        )

    def format(self, record: logging.LogRecord) -> str:
        """Apply traceback policy, strip internal attributes, and emit a single-line JSON string."""
        # Work on a copy: the record is shared by every handler of the logger,
        # and the steps below clear exc_info and remove the spark attributes.
        record = copy.copy(record)
        record = self.process_spark_log_record(record, self._multiline, self._tb_policy)

        # Enforce single-line invariant on exc field values.
        # process_spark_log_record handles SparkRecordAttrs records and clears exc_info.
        # For plain records, read traceback_policy from the record (if set) then collapse
        # or suppress so that no embedded newlines appear in JSON field values.
        tb_policy = getattr(record, "traceback_policy", self._tb_policy)
        if record.exc_info:
            if tb_policy == TracebackOptions.HIDE:
                # HIDE keeps the exception type and message, without location
                exc_type, exc_value = record.exc_info[0], record.exc_info[1]
                name = exc_type.__name__ if exc_type is not None else "UnknownError"
                record.exc_text = _single_line(f"{name}: {exc_value}")
                record.exc_info = None
            else:
                if not record.exc_text:
                    record.exc_text = self.formatException(record.exc_info)
                record.exc_text = record.exc_text.replace("\n", " ").replace("\r", " ").strip()
                record.exc_info = None
        elif record.exc_text:
            if tb_policy == TracebackOptions.HIDE:
                # The last line of a rendered traceback is "Type: message"
                lines = [line for line in record.exc_text.splitlines() if line.strip()]
                record.exc_text = _single_line(lines[-1]) if lines else None
            else:
                record.exc_text = record.exc_text.replace("\n", " ").replace("\r", " ").strip()

        # Remove Spark-internal attributes before JSON serialization.
        # SparkRecordAttrs contains TracebackType which is not JSON-serializable,
        # and _spark_exc is an internal protocol flag not intended for output.
        record.__dict__.pop("spark", None)
        record.__dict__.pop("_spark_exc", None)
        formatted: str = self._json_formatter.format(record)

        # Physical single-line invariant (JSON-safe newlines in raw output).
        return formatted.replace("\n", " ").replace("\r", " ").strip()
