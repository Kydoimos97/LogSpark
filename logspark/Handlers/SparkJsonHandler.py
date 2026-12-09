import logging
import sys

from .._Internal.Func import get_devnull
from .._Internal.State import is_dependency_available, is_silenced_mode
from ..Formatters import SparkJsonFormatter
from ..Types import MissingDependencyException
from ..Types.Options import TracebackOptions
from ..Types.Protocol import SupportsWrite


class SparkJsonHandler(logging.StreamHandler[SupportsWrite]):
    """
    Structured JSON logging handler backed by python-json-logger.

    Emits one JSON object per log record on a single line, making output
    suitable for log aggregation pipelines and production environments.
    Extra fields passed via ``extra=`` in log calls are included in the
    JSON object automatically.

    ``traceback_policy`` sets how exceptions are rendered into the
    single-line ``exc_info`` field, as for ``SparkTerminalHandler``; ``None``
    keeps the default (type, message and the raising frame).

    Requires python-json-logger; raises ``MissingDependencyException`` at
    construction time if the package is absent.
    """

    def __init__(
        self,
        stream: SupportsWrite | None = None,
        *,
        traceback_policy: "TracebackOptions | None" = None,
    ) -> None:
        """Initialize the handler with ``SparkJsonFormatter``; raises ``MissingDependencyException`` if python-json-logger is absent."""

        resolved: SupportsWrite
        if is_silenced_mode():
            resolved = get_devnull()
        else:
            resolved = stream if stream is not None else sys.stdout

        super().__init__(resolved)

        if not is_dependency_available("pythonjsonlogger"):
            # If requesting JSON logging but the dependency isn't available the difference is
            # not gracefully degradable and therefore will be raised as an error.
            raise MissingDependencyException(["python-json-logger"])

        self.setFormatter(
            SparkJsonFormatter(
                fmt=(
                    "%(name)s "
                    "%(asctime)s "
                    "%(levelname)-8s "
                    "%(message)s"
                    "%(filename)s:%(lineno)d "
                    "%(funcName)s "
                ),
                datefmt="%Y-%m-%d %H:%M:%S",
                tb_policy=traceback_policy,
            )
        )
