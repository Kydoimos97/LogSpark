"""The call location and the raising frame stay apart on every output path."""

import io
import json
import logging
import sys
from pathlib import Path

import pytest

from logspark.Core import SparkLogger
from logspark.Filters import PathNormalizationFilter
from logspark.Filters.TracebackPolicyFilter import TracebackPolicyFilter
from logspark.Formatters.SparkColorFormatter import SparkColorFormatter
from logspark.Handlers import SparkTerminalHandler
from logspark.Types.Options import PathResolutionSetting, TracebackOptions
from logspark.Types.SparkRecordAttrs import SparkRecordAttrs

from .exception_origin_helper import RAISE_LINE, raise_value_error

HELPER_FILE = "exception_origin_helper.py"
THIS_FILE = Path(__file__).name


def _exception_record() -> tuple[logging.LogRecord, int]:
    """A record logged from this file for an exception raised in the helper module."""
    try:
        raise_value_error()
    except ValueError:
        call_line = sys._getframe().f_lineno + 1
        record = logging.LogRecord(
            "t", logging.ERROR, __file__, call_line, "failed", (), sys.exc_info(), "caller"
        )
    return record, call_line


class TestFromRecord:
    def test_call_location_comes_from_the_record(self):
        record, call_line = _exception_record()
        spark = SparkRecordAttrs.from_record(record)
        assert spark.filename == THIS_FILE
        assert spark.lineno == call_line
        assert spark.function == "caller"

    def test_raising_frame_is_kept_apart(self):
        record, _ = _exception_record()
        spark = SparkRecordAttrs.from_record(record)
        assert spark.exc_filename == HELPER_FILE
        assert spark.exc_lineno == RAISE_LINE
        assert spark.exc_function == "raise_value_error"

    def test_origin_falls_back_to_call_location_without_traceback(self):
        record = logging.LogRecord("t", logging.INFO, __file__, 7, "m", (), None, "f")
        spark = SparkRecordAttrs.from_record(record)
        assert (spark.origin_filename, spark.origin_lineno, spark.origin_function) == (
            THIS_FILE,
            7,
            "f",
        )


class TestPathNormalization:
    def test_filter_keeps_both_locations_consistent(self):
        record, call_line = _exception_record()
        TracebackPolicyFilter().filter(record)
        PathNormalizationFilter(resolution_mode=PathResolutionSetting.FILE).filter(record)
        spark = record.spark
        assert (spark.filename, spark.lineno) == (THIS_FILE, call_line)
        assert (spark.exc_filename, spark.exc_lineno) == (HELPER_FILE, RAISE_LINE)
        assert spark.exc_filepath == Path(HELPER_FILE)


@pytest.fixture
def spark_logger():
    logger = SparkLogger("exception-origin")
    yield logger
    logger._reset()


def _log_exception(logger: SparkLogger) -> int:
    try:
        raise_value_error()
    except ValueError:
        call_line = sys._getframe().f_lineno + 1
        logger.exception("failed")
    return call_line


class TestRenderedOutput:
    def test_compact_points_at_the_raising_frame(self, spark_logger):
        stream = io.StringIO()
        spark_logger.configure(
            handler=SparkTerminalHandler(stream=stream, traceback_policy=TracebackOptions.COMPACT)
        )
        call_line = _log_exception(spark_logger)
        out = stream.getvalue()
        assert f'At "{HELPER_FILE}:{RAISE_LINE}", in raise_value_error' in out
        assert f"{THIS_FILE}:{call_line}" in out

    def test_color_header_shows_the_call_location(self, spark_logger):
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        handler.setFormatter(SparkColorFormatter(tb_policy=TracebackOptions.COMPACT))
        spark_logger.configure(handler=handler)
        call_line = _log_exception(spark_logger)
        out = stream.getvalue()
        header, _, _ = out.partition("\n")
        assert f"{THIS_FILE}:{call_line}" in header
        assert HELPER_FILE not in header
        assert f"{HELPER_FILE}:{RAISE_LINE}" in out

    def test_json_exc_info_points_at_the_raising_frame(self, spark_logger, require_json_logger):
        from logspark.Handlers import SparkJsonHandler

        stream = io.StringIO()
        spark_logger.configure(handler=SparkJsonHandler(stream=stream))
        call_line = _log_exception(spark_logger)
        line = json.loads(stream.getvalue())
        assert (line["filename"], line["lineno"]) == (THIS_FILE, call_line)
        assert f"{HELPER_FILE}:{RAISE_LINE} in raise_value_error" in line["exc_info"]
