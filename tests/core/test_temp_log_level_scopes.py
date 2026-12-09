"""TempLogLevel targets the chosen logger and restores its level across overlapping scopes."""

import logging
import threading

import pytest

from logspark import TempLogLevel
from logspark.Core import SparkLogger


@pytest.fixture
def own_logger():
    logger = SparkLogger("temp-level-scopes")
    logger.configure(level=logging.WARNING, handler=logging.NullHandler(), no_freeze=True)
    yield logger
    logger._reset()


class TestLoggerArgument:
    def test_changes_the_given_logger(self, own_logger):
        with TempLogLevel(logging.DEBUG, logger=own_logger):
            assert own_logger.level == logging.DEBUG
        assert own_logger.level == logging.WARNING

    def test_leaves_the_singleton_alone(self, own_logger, fresh_logger):
        fresh_logger.configure(level=logging.ERROR, handler=logging.NullHandler(), no_freeze=True)
        with TempLogLevel(logging.DEBUG, logger=own_logger):
            assert fresh_logger.level == logging.ERROR

    def test_debug_records_pass_inside_the_scope(self, own_logger):
        with TempLogLevel(logging.DEBUG, logger=own_logger):
            assert own_logger.isEnabledFor(logging.DEBUG)
        assert not own_logger.isEnabledFor(logging.DEBUG)


class TestOverlappingScopes:
    def test_recursive_decorated_function_restores_the_level(self, own_logger):
        @TempLogLevel(logging.DEBUG, logger=own_logger)
        def recurse(depth: int) -> None:
            assert own_logger.level == logging.DEBUG
            if depth:
                recurse(depth - 1)

        recurse(3)
        assert own_logger.level == logging.WARNING

    def test_inner_scope_exit_returns_to_the_outer_level(self, own_logger):
        with TempLogLevel(logging.INFO, logger=own_logger):
            with TempLogLevel(logging.DEBUG, logger=own_logger):
                assert own_logger.level == logging.DEBUG
            assert own_logger.level == logging.INFO
        assert own_logger.level == logging.WARNING

    def test_scope_restores_after_an_exception(self, own_logger):
        with pytest.raises(RuntimeError):
            with TempLogLevel(logging.DEBUG, logger=own_logger):
                raise RuntimeError("inside")
        assert own_logger.level == logging.WARNING

    def test_overlapping_threads_restore_the_original_level(self, own_logger):
        first_entered = threading.Event()
        second_entered = threading.Event()
        first_exited = threading.Event()
        level_while_second_open: list[int] = []
        scope = TempLogLevel(logging.DEBUG, logger=own_logger)

        @scope
        def first() -> None:
            first_entered.set()
            second_entered.wait(timeout=5)

        @scope
        def second() -> None:
            second_entered.set()
            first_exited.wait(timeout=5)
            level_while_second_open.append(own_logger.level)

        t1 = threading.Thread(target=first)
        t1.start()
        first_entered.wait(timeout=5)
        t2 = threading.Thread(target=second)
        t2.start()
        t1.join(timeout=5)
        first_exited.set()
        t2.join(timeout=5)
        assert level_while_second_open == [logging.DEBUG]
        assert own_logger.level == logging.WARNING

    def test_scope_left_in_another_thread_restores_the_level(self, own_logger):
        """A generator entered in one thread and finished in another (a thread pool)."""
        scope = TempLogLevel(logging.DEBUG, logger=own_logger)

        def stream():
            with scope:
                yield own_logger.level
                yield own_logger.level

        generator = stream()
        assert next(generator) == logging.DEBUG
        finisher = threading.Thread(target=lambda: list(generator))
        finisher.start()
        finisher.join(timeout=5)
        assert own_logger.level == logging.WARNING
