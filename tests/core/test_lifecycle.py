"""
Test lifecycle behavior: configure → freeze → _reset workflow.

Tests the core lifecycle semantics of LogSpark logger including:
- configure() auto-freeze behavior
- frozen configuration immutability
- _reset() reset behavior
- unconfigured usage warnings
"""

import logging
import warnings
from unittest.mock import patch

import pytest
from hypothesis import given
from hypothesis import strategies as st

from logspark.Instance import spark_logger as logger
from logspark.Core import SparkLogger
from logspark.Handlers import SparkTerminalHandler
from logspark.Types import FrozenClassException, InvalidConfigurationError
from logspark.Types.Exceptions import SparkLoggerUnconfiguredUsageWarning


class TestLifecycleWorkflow:
    """Test the configure → freeze → _reset workflow."""

    def test_configure_auto_freeze_behavior(self, fresh_logger):
        """Test that configure() automatically freezes configuration."""
        # Initially not frozen
        assert not fresh_logger.frozen

        # Configure should auto-freeze
        fresh_logger.configure()

        # Should now be frozen
        assert fresh_logger.frozen

    def test_frozen_configuration_immutability(self, fresh_logger):
        """Test that frozen configuration cannot be changed."""
        # Configure and freeze
        fresh_logger.configure()
        assert fresh_logger.frozen

        # Attempting to configure again should raise error
        with pytest.raises(FrozenClassException, match="Cannot configure logger after freeze"):
            fresh_logger.configure()

    def test_configure_ddtrace_filter_duplicate_prevention(self, fresh_logger):
        """Test that DDTrace filter is not duplicated on reconfigure after _reset."""
        from logspark.Filters.DDTraceInjectionFilter import DDTraceInjectionFilter

        fresh_logger.configure()

        ddtrace_filters = [f for f in fresh_logger.filters if isinstance(f, DDTraceInjectionFilter)]
        initial_count = len(ddtrace_filters)

        fresh_logger._reset()
        fresh_logger.configure()

        ddtrace_filters = [f for f in fresh_logger.filters if isinstance(f, DDTraceInjectionFilter)]
        assert len(ddtrace_filters) == initial_count

    def test_configure_fast_mode_keeps_the_terminal_handler(self, fresh_logger):
        """Fast mode changes callsite resolution only; configure() still writes output."""
        with patch.dict("os.environ", {"LOGSPARK_MODE": "fast"}):
            fresh_logger.configure()

            assert len(fresh_logger.handlers) == 1
            assert isinstance(fresh_logger.handlers[0], SparkTerminalHandler)

    def test_kill_reset_behavior(self, fresh_logger):
        """Test that _reset() resets logger to unconfigured state."""
        # Configure and verify frozen state
        fresh_logger.configure()
        assert fresh_logger.frozen

        # Kill should reset everything
        fresh_logger._reset()

        # Should be back to unconfigured state
        assert not fresh_logger.frozen

        # Should be able to configure again
        fresh_logger.configure()
        assert fresh_logger.frozen

    def test_unconfigured_usage_warnings(self, fresh_logger):
        """Test that unconfigured usage emits warnings unless silenced."""
        # Using logger before configuration should emit warning
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")

            fresh_logger.info("test message")

            # Should have emitted SparkLoggerUnconfiguredUsageWarning
            assert len(w) == 1
            assert issubclass(w[0].category, SparkLoggerUnconfiguredUsageWarning)
            assert "Logger used before configuration" in str(w[0].message)

    def test_unconfigured_usage_warnings_silenced_mode(self, fresh_logger):
        """Test that unconfigured usage warnings are still emitted in silenced mode."""
        with patch.dict("os.environ", {"LOGSPARK_MODE": "silenced"}):
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")

                fresh_logger.info("test message")

                # Should still emit warnings in silenced mode (silenced only affects output, not warnings)
                unconfigured_warnings = [
                    warning
                    for warning in w
                    if issubclass(warning.category, SparkLoggerUnconfiguredUsageWarning)
                ]
                assert len(unconfigured_warnings) == 1

    def test_configure_no_freeze_option(self, fresh_logger):
        """Test that no_freeze=True prevents automatic freezing."""
        fresh_logger.configure(no_freeze=True)

        assert not fresh_logger.frozen

        # Should be able to configure again since not frozen
        fresh_logger.configure(no_freeze=True)
        assert not fresh_logger.frozen

        # Manual freeze should work
        fresh_logger.freeze()
        assert fresh_logger.frozen

    def test_freeze_without_configuration_error(self, fresh_logger):
        """Test that freeze() without configuration raises error."""
        # Attempting to freeze without configuration should raise error
        with pytest.raises(
            InvalidConfigurationError, match="The logger has to be is_configured by calling configure"
        ):
            fresh_logger.freeze()

    def test_config_property_access_before_configuration(self, fresh_logger):
        """Test that is_configured is False before configuration."""
        assert fresh_logger.is_configured is False

    def test_config_property_access_after_configuration(self, fresh_logger):
        """Test that is_configured is True and level is set after configuration."""
        fresh_logger.configure()

        assert fresh_logger.is_configured is True
        assert fresh_logger.level == logging.INFO

    def test_instance_is_stdlib_logger(self, fresh_logger):
        """Test that fresh_logger is itself a logging.Logger instance."""
        assert isinstance(fresh_logger, logging.Logger)
        assert fresh_logger.name == "LogSpark"

    def test_kill_clears_singleton_state(self):
        """Test that _reset() properly clears singleton state and maintains singleton identity."""
        from logspark.Instance import spark_logger

        # Record initial singleton identity
        logger_id = id(spark_logger)

        # Configure the singleton
        spark_logger.configure()
        assert spark_logger.frozen

        # _reset() should unfreeze and unconfigure
        spark_logger._reset()
        assert not spark_logger.frozen
        assert not spark_logger.is_configured

        # Singleton identity should be preserved (same object)
        assert id(spark_logger) == logger_id

        # Should be able to reconfigure
        spark_logger.configure()
        assert spark_logger.frozen

        # Clean up
        spark_logger._reset()


class TestIsEnabledForCacheCoherence:
    """
    Tests that isEnabledFor cache stays coherent across configure() calls.

    SparkLogger is not registered in loggerDict, so manager._clear_cache()
    (triggered inside setLevel) never reaches this instance. Without an
    explicit self._cache.clear() in _apply_config, stale cache entries from
    a pre-configure debug/info call would survive the configure() call and
    silently suppress records at levels that the new configuration allows.
    """

    def test_debug_records_emit_after_configure_debug_level(self, fresh_logger):
        """
        Records at DEBUG level must emit after configure(level=DEBUG), even when
        a pre-configure call has cached isEnabledFor(DEBUG) = False.
        """
        captured = []

        class Capture(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                captured.append(record)

        # Trigger a pre-configure debug call. This sets the pre-config handler
        # at INFO level and causes isEnabledFor(DEBUG) to be evaluated and
        # cached as False while the effective level is INFO.
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fresh_logger.debug("pre-configure probe")

        assert not fresh_logger.is_configured
        # Cache now contains isEnabledFor(DEBUG) = False (level was INFO)
        assert fresh_logger._cache.get(logging.DEBUG) is False  # type: ignore[attr-defined]

        # Configure at DEBUG — _apply_config must clear the stale cache entry
        fresh_logger.configure(level=logging.DEBUG, handler=Capture(), no_freeze=True)

        assert fresh_logger.isEnabledFor(logging.DEBUG)

        fresh_logger.debug("post-configure debug message")

        assert len(captured) == 1
        assert captured[0].getMessage() == "post-configure debug message"

    def test_info_records_emit_after_configure_debug_level(self, fresh_logger):
        """
        Records at INFO level must emit after configure(level=DEBUG), even when
        a pre-configure call has cached isEnabledFor(INFO) in an intermediate state.
        """
        captured = []

        class Capture(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                captured.append(record)

        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fresh_logger.debug("pre-configure probe")

        fresh_logger.configure(level=logging.DEBUG, handler=Capture(), no_freeze=True)

        fresh_logger.info("post-configure info message")

        assert any(r.getMessage() == "post-configure info message" for r in captured)

    def test_level_downgrade_suppresses_records_immediately(self, fresh_logger):
        """
        After configuring at WARNING, DEBUG and INFO calls must not emit.
        Cache coherence works in both directions.
        """
        captured = []

        class Capture(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                captured.append(record)

        fresh_logger.configure(level=logging.WARNING, handler=Capture())

        fresh_logger.debug("should be suppressed")
        fresh_logger.info("should be suppressed")
        fresh_logger.warning("should emit")

        assert len(captured) == 1
        assert captured[0].getMessage() == "should emit"


class TestLifecycleProperties:
    """Property-based tests for lifecycle behavior."""

    def test_property_configure_auto_freeze(self, fresh_logger):
        """

        For any valid configuration parameters, configure() should automatically freeze the logger.

        """
        from hypothesis import given
        from hypothesis import strategies as st

        from logspark.Types.Options import TracebackOptions

        @given(
            level=st.sampled_from([
                logging.DEBUG,
                logging.INFO,
                logging.WARNING,
                logging.ERROR,
                logging.CRITICAL,
            ]),
            traceback_policy=st.sampled_from([
                TracebackOptions.HIDE,
                TracebackOptions.COMPACT,
                TracebackOptions.FULL,
            ]),
            no_freeze=st.booleans(),
        )
        def property_test(level, traceback_policy, no_freeze):
            fresh_logger._reset()  # Reset for each iteration

            # Configure with random parameters
            fresh_logger.configure(no_freeze=no_freeze)

            # Should be frozen unless no_freeze=True
            if no_freeze:
                assert not fresh_logger.frozen
            else:
                assert fresh_logger.frozen

        property_test()

    def test_property_frozen_configuration_immutability(self, fresh_logger):
        """

        For any frozen logger, attempting to configure should raise FrozenClassException.

        """
        from hypothesis import given
        from hypothesis import strategies as st

        @given(
            initial_level=st.sampled_from([logging.DEBUG, logging.INFO, logging.WARNING]),
            second_level=st.sampled_from([logging.ERROR, logging.CRITICAL]),
        )
        def property_test(initial_level, second_level):
            fresh_logger._reset()  # Reset for each iteration

            # Configure and freeze
            fresh_logger.configure()
            assert fresh_logger.frozen

            # Any attempt to reconfigure should fail
            with pytest.raises(FrozenClassException):
                fresh_logger.configure()

        property_test()

    def test_property_unconfigured_usage_warning(self, fresh_logger):
        """

        For any logging call on unconfigured logger, SparkLoggerUnconfiguredUsageWarning should be emitted regardless of mode.

        """
        from hypothesis import given
        from hypothesis import strategies as st

        @given(
            log_method=st.sampled_from(["debug", "info", "warning", "error", "critical"]),
            message=st.text(min_size=1, max_size=100),
            silenced=st.booleans(),
        )
        def property_test(log_method, message, silenced):
            fresh_logger._reset()  # Reset for each iteration

            env_patch = {"LOGSPARK_MODE": "silenced"} if silenced else {}

            with patch.dict("os.environ", env_patch, clear=False):
                with warnings.catch_warnings(record=True) as w:
                    warnings.simplefilter("always")

                    # Call the logging method
                    getattr(fresh_logger, log_method)(message)

                    # Check warning behavior - warnings should always be emitted
                    unconfigured_warnings = [
                        warning
                        for warning in w
                        if issubclass(warning.category, SparkLoggerUnconfiguredUsageWarning)
                    ]

                    # Warnings should be emitted regardless of silenced mode
                    assert len(unconfigured_warnings) == 1

        property_test()

    def test_property_kill_reset_behavior(self, fresh_logger):
        """

        For any is_configured logger, _reset() should reset to unconfigured state allowing reconfiguration.

        """
        from hypothesis import given
        from hypothesis import strategies as st

        @given(
            initial_level=st.sampled_from([logging.DEBUG, logging.INFO, logging.WARNING]),
            second_level=st.sampled_from([logging.ERROR, logging.CRITICAL]),
        )
        def property_test(initial_level, second_level):
            fresh_logger._reset()  # Reset for each iteration

            # Configure initially
            fresh_logger.configure()
            assert fresh_logger.frozen

            # Kill should reset
            fresh_logger._reset()
            assert not fresh_logger.frozen

            # Should be able to reconfigure
            fresh_logger.configure(level=second_level)
            assert fresh_logger.frozen
            assert fresh_logger.level == second_level

        property_test()


class TestSingletonProperties:
    """Property-based tests for singleton behavior"""

    @given(st.integers(min_value=1, max_value=10))
    def test_singleton_identity_consistency(self, num_imports):
        """Test that logger and logmanager imports return the same singleton instances"""
        from logspark.Instance import spark_logger as logger2
        from logspark.Instance import spark_log_manager

        logger1 = logger

        from logspark.Instance import spark_log_manager as manager2

        manager1 = spark_log_manager

        assert logger1 is logger2
        assert manager1 is manager2
        assert logger1 is logger
        assert manager1 is spark_log_manager

        for _ in range(num_imports):
            temp_logger = logger
            temp_manager = spark_log_manager

            assert temp_logger is logger1
            assert temp_manager is manager1


class TestImportOrderProperties:
    """Property-based tests for import order independence"""

    pass  # Tests removed - incorrect assumptions about automatic logger adoption


class TestSparkLoggerUncoveredBranches:
    """Cover the remaining branches in SparkLogger that lack direct tests."""

    def test_is_configured_setter_raises_when_no_handlers(self, fresh_logger):
        """Setting is_configured=True with no handlers raises InvalidConfigurationError."""
        with pytest.raises(InvalidConfigurationError):
            fresh_logger.is_configured = True

    def test_add_handler_duplicate_type_emits_warning(self, fresh_logger):
        """addHandler with a same-type handler and dedupe=False emits a warning."""
        fresh_logger.configure(no_freeze=True)
        h1 = logging.StreamHandler()
        h2 = logging.StreamHandler()
        fresh_logger.addHandler(h1)
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            fresh_logger.addHandler(h2)
        assert any("Duplicate active handler" in str(warning.message) for warning in w)

    def test_add_handler_duplicate_type_dedupe_removes_existing(self, fresh_logger):
        """addHandler with dedupe=True removes the existing same-type handler."""
        fresh_logger.configure(no_freeze=True)
        h1 = logging.StreamHandler()
        h2 = logging.StreamHandler()
        fresh_logger.addHandler(h1)
        fresh_logger.addHandler(h2, dedupe=True)
        assert h1 not in fresh_logger.handlers
        assert h2 in fresh_logger.handlers

    def test_add_filter_frozen_raises(self, fresh_logger):
        """addFilter on a frozen logger raises FrozenClassException."""
        fresh_logger.configure()
        with pytest.raises(FrozenClassException, match="Cannot add filters"):
            fresh_logger.addFilter(logging.Filter())

    def test_add_filter_duplicate_type_dedupe_removes_existing(self, fresh_logger):
        """addFilter with dedupe=True removes the existing same-type filter."""
        fresh_logger.configure(no_freeze=True)
        f1 = logging.Filter()
        f2 = logging.Filter()
        fresh_logger.addFilter(f1)
        fresh_logger.addFilter(f2, dedupe=True)
        assert f1 not in fresh_logger.filters
        assert f2 in fresh_logger.filters

    def test_frozen_setter_true_freezes_logger(self, fresh_logger):
        """Assigning True to the frozen property calls freeze()."""
        fresh_logger.configure(no_freeze=True)
        assert not fresh_logger.frozen
        fresh_logger.frozen = True
        assert fresh_logger.frozen

    def test_frozen_setter_false_raises_value_error(self, fresh_logger):
        """Assigning False to the frozen property raises ValueError."""
        fresh_logger.configure()
        with pytest.raises(ValueError, match="Cannot unfreeze"):
            fresh_logger.frozen = False
