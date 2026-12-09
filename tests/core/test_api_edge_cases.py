"""unify() with empty lists, dedupe with several duplicates, reconfiguration, and _reset() edges."""

import io
import logging
import warnings

import pytest

from logspark.Core import SparkLogger, SparkLogManager
from logspark.Filters import PathNormalizationFilter
from logspark.Filters.TracebackPolicyFilter import TracebackPolicyFilter
from logspark.Handlers import SparkPreConfigHandler, SparkTerminalHandler


@pytest.fixture
def logger():
    instance = SparkLogger("api-edge-cases")
    yield instance
    instance._reset()


@pytest.fixture
def third_party():
    stdlib_logger = logging.getLogger("api-edge-cases.third-party")
    yield stdlib_logger
    stdlib_logger.handlers.clear()
    stdlib_logger.filters.clear()


class TestUnifyEmptyLists:
    def test_empty_handler_list_removes_all_handlers(self, third_party):
        third_party.addHandler(logging.NullHandler())
        manager = SparkLogManager()
        manager.adopt(third_party)
        manager.unify(handlers=[])
        assert third_party.handlers == []

    def test_empty_filter_list_removes_all_filters(self, third_party):
        third_party.addFilter(logging.Filter())
        manager = SparkLogManager()
        manager.adopt(third_party)
        manager.unify(filters=[])
        assert third_party.filters == []

    def test_none_leaves_handlers_alone(self, third_party):
        handler = logging.NullHandler()
        third_party.addHandler(handler)
        manager = SparkLogManager()
        manager.adopt(third_party)
        manager.unify(level=logging.WARNING)
        assert third_party.handlers == [handler]

    def test_empty_list_wins_over_the_spark_logger_copy(self, logger, third_party):
        logger.configure(handler=logging.NullHandler())
        manager = SparkLogManager()
        manager.adopt(third_party)
        manager.unify(spark_logger_instance=logger, handlers=[])
        assert third_party.handlers == []
        assert third_party.filters == logger.filters


class TestDedupe:
    def test_dedupe_removes_every_existing_duplicate_handler(self, logger):
        logger.eject_handlers()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            logger.addHandler(logging.NullHandler())
            logger.addHandler(logging.NullHandler())
        logger.addHandler(logging.NullHandler(), dedupe=True)
        assert len(logger.handlers) == 1

    def test_dedupe_removes_every_existing_duplicate_filter(self, logger):
        logger.eject_filters()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            logger.addFilter(TracebackPolicyFilter())
            logger.addFilter(TracebackPolicyFilter())
        logger.addFilter(TracebackPolicyFilter(), dedupe=True)
        assert len(logger.filters) == 1


class TestReconfigure:
    def test_second_configure_does_not_stack_filters(self, logger):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            logger.configure(handler=logging.NullHandler(), no_freeze=True)
            logger.configure(handler=logging.NullHandler(), no_freeze=True)
        kinds = [type(f) for f in logger.filters]
        assert kinds.count(TracebackPolicyFilter) == 1
        assert kinds.count(PathNormalizationFilter) == 1
        assert not [w for w in caught if "Duplicate active filter" in str(w.message)]


class TestReset:
    def test_handler_added_after_reset_receives_records(self, logger):
        logger.configure(handler=logging.NullHandler(), no_freeze=True)
        logger._reset()
        stream = io.StringIO()
        logger.addHandler(logging.StreamHandler(stream))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            logger.warning("after reset")
        assert "after reset" in stream.getvalue()
        assert not any(isinstance(h, SparkPreConfigHandler) for h in logger.handlers)

    def test_reset_leaves_a_stdlib_logger_of_the_same_name(self):
        stdlib_logger = logging.getLogger("api-edge-cases-shared-name")
        spark = SparkLogger("api-edge-cases-shared-name")
        spark._reset()
        assert logging.getLogger("api-edge-cases-shared-name") is stdlib_logger


class TestExceptionWithoutActiveException:
    def test_no_placeholder_traceback(self, logger):
        stream = io.StringIO()
        logger.configure(handler=SparkTerminalHandler(stream=stream))
        logger.exception("no exception active")
        out = stream.getvalue()
        assert "no exception active" in out
        assert "NoneType" not in out
