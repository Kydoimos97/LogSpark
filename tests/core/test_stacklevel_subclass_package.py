"""A SparkLogger subclass marks only its own module internal, not its whole package."""

import io
import logging
import sys
import types

import pytest

from logspark._Internal.Func.resolve_stacklevel import _get_mro_prefixes

WRAPPER_SOURCE = """
from logspark.Core import SparkLogger


class PackageLogger(SparkLogger):
    def audit(self, message):
        self.info("AUDIT " + message)
"""

CALLER_SOURCE = """
def handle(logger):
    logger.info("from caller")
    logger.audit("via wrapper")
"""


def _install_module(monkeypatch, name: str, source: str) -> types.ModuleType:
    module = types.ModuleType(name)
    module.__file__ = f"{name.replace('.', '/')}.py"
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source, module.__file__, "exec"), module.__dict__)
    return module


@pytest.fixture
def package(monkeypatch):
    _install_module(monkeypatch, "spark_pkg_fixture", "")
    wrapper = _install_module(monkeypatch, "spark_pkg_fixture.logging_setup", WRAPPER_SOURCE)
    caller = _install_module(monkeypatch, "spark_pkg_fixture.api", CALLER_SOURCE)
    return wrapper, caller


def test_prefixes_hold_the_defining_module_only(package):
    wrapper, _ = package
    prefixes = _get_mro_prefixes(wrapper.PackageLogger)
    assert "spark_pkg_fixture.logging_setup" in prefixes
    assert "spark_pkg_fixture" not in prefixes


def test_callers_in_the_same_package_are_the_callsite(package):
    wrapper, caller = package
    logger = wrapper.PackageLogger("subclass-package")
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging.Formatter("%(filename)s %(funcName)s %(message)s"))
    logger.configure(handler=handler)
    try:
        caller.handle(logger)
    finally:
        logger._reset()
    lines = stream.getvalue().splitlines()
    assert lines == ["api.py handle from caller", "api.py handle AUDIT via wrapper"]
