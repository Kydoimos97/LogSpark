"""The JSON handler leaves the shared record alone for the other handlers of a logger."""

import io
import json

import pytest

from logspark.Core import SparkLogger
from logspark.Handlers import SparkTerminalHandler
from logspark.Types.Options import TracebackOptions

pytest.importorskip("pythonjsonlogger")

from logspark.Handlers import SparkJsonHandler  # noqa: E402


@pytest.fixture
def logger():
    instance = SparkLogger("json-shared-record")
    yield instance
    instance._reset()


def _log_division_error(logger: SparkLogger) -> None:
    try:
        _ = 1 / 0
    except ZeroDivisionError:
        logger.exception("failed")


def test_terminal_after_json_hide_keeps_its_own_policy(logger):
    json_stream, terminal_stream = io.StringIO(), io.StringIO()
    logger.configure(
        handler=SparkJsonHandler(stream=json_stream, traceback_policy=TracebackOptions.HIDE),
        no_freeze=True,
    )
    logger.addHandler(
        SparkTerminalHandler(stream=terminal_stream, traceback_policy=TracebackOptions.COMPACT)
    )
    _log_division_error(logger)
    assert json.loads(json_stream.getvalue())["exc_info"] == "ZeroDivisionError: division by zero"
    assert 'At "test_json_handler_shared_record.py:' in terminal_stream.getvalue()


def test_two_json_handlers_write_the_same_line(logger):
    first, second = io.StringIO(), io.StringIO()
    logger.configure(handler=SparkJsonHandler(stream=first), no_freeze=True)
    logger.addHandler(SparkJsonHandler(stream=second), dedupe=False)
    _log_division_error(logger)
    one, two = json.loads(first.getvalue()), json.loads(second.getvalue())
    one.pop("asctime"), two.pop("asctime")
    assert one == two


def test_every_json_handler_gets_the_filepath(logger):
    first, second = io.StringIO(), io.StringIO()
    logger.configure(handler=SparkJsonHandler(stream=first), no_freeze=True)
    logger.addHandler(SparkJsonHandler(stream=second), dedupe=False)
    logger.info("plain record")
    one, two = json.loads(first.getvalue()), json.loads(second.getvalue())
    assert one["filepath"].endswith("test_json_handler_shared_record.py")
    assert two["filepath"] == one["filepath"]
