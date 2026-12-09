import threading
from collections.abc import Callable
from functools import wraps
from types import TracebackType
from typing import TYPE_CHECKING, Any

from .._Internal.Func import validate_level

if TYPE_CHECKING:
    from .SparkLogger import SparkLogger


class _ActiveScopes:
    """
    Book-keeping of the open ``TempLogLevel`` scopes per logger.

    The level of a logger is process-wide, so scopes that overlap (nested,
    recursive or in other threads) share it. The first scope records the
    original level; each scope that exits removes its own entry and the logger
    takes the level of the most recent scope still open, or the original level
    once none is left.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # id(logger) -> (logger, original level, open scopes as (token, level))
        self._scopes: dict[int, tuple["SparkLogger", int, list[tuple[object, int]]]] = {}

    def enter(self, logger: "SparkLogger", level: int) -> object:
        token = object()
        with self._lock:
            entry = self._scopes.get(id(logger))
            if entry is None:
                entry = (logger, logger.level, [])
                self._scopes[id(logger)] = entry
            entry[2].append((token, level))
            _set_level(logger, level)
        return token

    def exit(self, logger: "SparkLogger", token: object) -> None:
        with self._lock:
            entry = self._scopes.get(id(logger))
            if entry is None:
                return
            _, original_level, scopes = entry
            scopes[:] = [scope for scope in scopes if scope[0] is not token]
            if scopes:
                _set_level(logger, scopes[-1][1])
            else:
                del self._scopes[id(logger)]
                _set_level(logger, original_level)


def _set_level(logger: "SparkLogger", level: int) -> None:
    logger.setLevel(level)
    # SparkLogger is not in loggerDict, so manager._clear_cache() (called by
    # setLevel) never reaches it; clear the isEnabledFor cache here.
    getattr(logger, "_cache", {}).clear()


_ACTIVE_SCOPES = _ActiveScopes()


class TempLogLevel:
    """
    Context manager and decorator for temporary logging level adjustments.

    Temporarily changes a SparkLogger's level without touching the frozen
    configuration. The original level is restored when the last open scope on
    that logger exits or the decorated function returns.

    Usage as a context manager::

        with TempLogLevel(logging.DEBUG):
            logger.debug("visible only inside this block")

    Usage as a decorator::

        @TempLogLevel(logging.DEBUG)
        def process_order(order_id: str) -> None:
            logger.debug("visible during this call")

    ``logger`` selects the logger to change; by default it is the singleton
    from ``logspark.Instance``. The level of a logger is process-wide: scopes
    that overlap, in nested or recursive calls or in other threads, share it.
    While several are open the most recently entered one sets the level, and
    the original level comes back when the last one exits.

    Only the logger level is affected. Handlers, formatters, filters, and
    the frozen configuration remain unchanged.
    """

    def __init__(self, level: str | int, logger: "SparkLogger | None" = None) -> None:
        """Store and validate the target level, and the logger to change."""
        self.target_level = validate_level(level)
        self._logger = logger
        # Open scopes of this instance, shared by all threads. They all carry
        # the same target level, so whichever thread exits may close any of
        # them; this keeps a scope that is left in another thread (a generator
        # resumed from a thread pool) from staying open.
        self._open_scopes: list[tuple["SparkLogger", object]] = []
        self._open_lock = threading.Lock()

    def _resolve_logger(self) -> "SparkLogger":
        if self._logger is not None:
            return self._logger
        from ..Instance import spark_logger

        return spark_logger

    def __enter__(self) -> "TempLogLevel":
        """Open a scope: set the target level on the logger."""
        logger = self._resolve_logger()
        token = _ACTIVE_SCOPES.enter(logger, self.target_level)
        with self._open_lock:
            self._open_scopes.append((logger, token))
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Close one open scope of this instance."""
        with self._open_lock:
            if not self._open_scopes:
                return
            logger, token = self._open_scopes.pop()
        _ACTIVE_SCOPES.exit(logger, token)

    def __call__(self, func: Callable[..., Any]) -> Callable[..., Any]:
        """Decorator usage: run the function inside a scope."""

        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            with self:
                return func(*args, **kwargs)

        return wrapper
