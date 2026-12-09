"""Pre-configuration warning on a new logger, fatal() before configure, and fast-mode output."""

import io
import logging
import warnings
from unittest.mock import patch

from logspark.Core import SparkLogger
from logspark.Handlers import SparkTerminalHandler
from logspark.Types import SparkLoggerUnconfiguredUsageWarning


def _unconfigured_warnings(caught: list[warnings.WarningMessage]) -> list[warnings.WarningMessage]:
    return [w for w in caught if issubclass(w.category, SparkLoggerUnconfiguredUsageWarning)]


def _new_logger_with_quiet_fallback(name: str) -> SparkLogger:
    logger = SparkLogger(name)
    logger.handlers[0].setStream(io.StringIO())
    return logger


class TestPreConfigurationWarning:
    def test_new_logger_warns_once_before_configure(self):
        logger = _new_logger_with_quiet_fallback("preconfig-new")
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            logger.info("first")
            logger.info("second")
        assert len(_unconfigured_warnings(caught)) == 1

    def test_fatal_goes_through_the_pre_configuration_path(self):
        logger = _new_logger_with_quiet_fallback("preconfig-fatal")
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            logger.fatal("fatal before configure")
        assert len(_unconfigured_warnings(caught)) == 1
        assert "fatal before configure" in logger.handlers[0].stream.getvalue()

    def test_no_warning_after_configure(self):
        logger = SparkLogger("preconfig-configured")
        logger.configure(handler=logging.NullHandler())
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            logger.info("configured")
        assert not _unconfigured_warnings(caught)


class TestFastMode:
    def test_fast_mode_writes_records(self):
        stream = io.StringIO()
        logger = SparkLogger("fast-mode-output")
        with patch.dict("os.environ", {"LOGSPARK_MODE": "fast"}):
            logger.configure()
            handler = logger.handlers[0]
            assert isinstance(handler, SparkTerminalHandler)
            handler.setStream(stream)
            logger.info("fast mode record")
        assert "fast mode record" in stream.getvalue()
