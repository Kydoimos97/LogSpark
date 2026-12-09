# Component Reference

Full API reference for all LogSpark components. For conceptual background, see [Concepts](concepts.md) and the [Glossary](glossary.md).

---

## Handlers

Handlers route log records to a destination. Each handler owns its formatter. See [Glossary: Handler](glossary.md#handler).

---

### SparkTerminalHandler

Human-readable terminal output. Default handler when `configure()` is called without an explicit handler. Uses ANSI color output on color-compatible terminals (`SparkColorFormatter`) and falls back to plain text (`SparkBaseFormatter`) on non-color terminals.

```python
from logspark.Handlers import SparkTerminalHandler
from logspark.Instance import spark_logger as logger

logger.configure(handler=SparkTerminalHandler(level="DEBUG", show_function=True))
```

| Parameter | Type | Default | Description |
|---|---|---|---|
| `level` | `int \| str` | `NOTSET` | Minimum level for this handler |
| `stream` | `SupportsWrite` | `sys.stdout` | Output stream |
| `use_color` | `bool` | `True` | Enable ANSI color output if the terminal supports it |
| `show_time` | `bool` | `True` | Include timestamp |
| `show_level` | `bool` | `True` | Include level name |
| `show_path` | `bool` | `True` | Include file path and line number |
| `show_function` | `bool` | `False` | Include calling function name |
| `traceback_policy` | [`TracebackOptions`](glossary.md#tracebackoptions) | `None` | Traceback rendering policy |
| `multiline` | `bool` | `True` | Allow multiline output |
| `level_width` | `int` | `9` | Character width reserved for the level name column |
| `log_time_format` | `str` | `"%H:%M:%S"` | strftime format for timestamps |

---

### SparkJsonHandler

Single-line JSON output for production and log aggregation pipelines.

```python
from logspark.Handlers import SparkJsonHandler
from logspark.Instance import spark_logger as logger

logger.configure(handler=SparkJsonHandler())
```

| Parameter | Type | Default | Description |
|---|---|---|---|
| `stream` | `SupportsWrite` | `sys.stdout` | Output stream |
| `traceback_policy` | `TracebackOptions \| None` | `None` | How exceptions are written into `exc_info`: `HIDE` gives type and message, `COMPACT` adds the raising frame, `FULL` the whole traceback on one line. `None` writes type, message and the raising frame. |

**Output invariants:**

- One JSON object per line, always
- No ANSI escape codes
- Exception tracebacks flattened to single-line strings before serialization
- `extra` fields appear as top-level JSON keys
- `filepath` carries the path LogSpark resolved for the record (for example the path relative to the project root), when a LogSpark filter ran on it; `filename` stays the base name
- uvicorn's `color_message` extra is left out

**Requires:** `python-json-logger`

---

### SparkRichHandler

Rich-enhanced terminal output with structured column layout, OSC 8 hyperlink file paths, and improved exception rendering. Must be passed explicitly to `configure()` — it is not selected automatically.

```python
from logspark.Handlers.Rich.SparkRichHandler import SparkRichHandler
from logspark.Types.Options import SparkRichHandlerSettings
from logspark.Instance import spark_logger as logger

settings = SparkRichHandlerSettings(min_message_width=60, max_path_width=40)
logger.configure(handler=SparkRichHandler(show_function=True, settings=settings))
```

| Parameter | Type | Default | Description |
|---|---|---|---|
| `level` | `int \| str` | `NOTSET` | Minimum level for this handler |
| `console` | `Console` | `None` | Pre-configured Rich Console. Mutually exclusive with `stream`. |
| `stream` | `SupportsWrite` | `None` | Output stream. Used to construct a Console internally. |
| `use_color` | `bool` | `True` | Enable color output |
| `traceback_policy` | [`TracebackOptions`](glossary.md#tracebackoptions) | `COMPACT` | Traceback rendering policy |
| `show_time` | `bool` | `True` | Include timestamp column |
| `show_level` | `bool` | `True` | Include level column |
| `show_path` | `bool` | `True` | Include path column |
| `show_function` | `bool` | `False` | Include function name column |
| `log_time_format` | `str` | `"%H:%M:%S"` | Timestamp format |
| `settings` | `SparkRichHandlerSettings` | `None` | Advanced layout settings (see below) |

**SparkRichHandlerSettings:**

| Field | Type | Default | Description |
|---|---|---|---|
| `min_message_width` | `int` | `40` | Minimum character width reserved for the message column |
| `max_path_width` | `int` | `40` | Maximum character width for the path column |
| `max_function_width` | `int` | `25` | Maximum character width for the function name column |
| `omit_repeated_times` | `bool` | `True` | Suppress duplicate timestamps on consecutive lines |
| `enable_link_path` | `bool` | `True` | Render file paths as OSC 8 hyperlinks in supporting terminals |
| `tracebacks_width` | `int \| None` | `None` | Override traceback panel width |
| `tracebacks_extra_lines` | `int` | `3` | Extra context lines around exception frames |
| `indent_guide` | `str \| None` | `"\|"` | Character used for multiline indent guides |
| `level_width` | `int` | `9` | Character width reserved for the level name column |

**Requires:** `rich`

---

## Filters

Filters enrich log records before they reach a handler, and optionally reject records. See [Glossary: Filter](glossary.md#filter).

Filters listed here are attached automatically by `configure()` when the relevant option is set. You only need to attach them manually when building a custom pipeline without using `configure()`.

---

### PathNormalizationFilter

Rewrites file path information on the log record according to the configured [`PathResolutionSetting`](glossary.md#pathresolutionsetting). Also attaches a `file://` URI used to render OSC 8 hyperlinks in supporting terminals.

Attached automatically when `configure()` is called with a `path_resolution` setting.

```python
from logspark.Filters import PathNormalizationFilter
from logspark.Types.Options import PathResolutionSetting

f = PathNormalizationFilter(resolution_mode=PathResolutionSetting.RELATIVE)
```

After this filter runs, the record carries `record.spark.filepath`, `record.spark.filename`, `record.spark.lineno`, and `record.spark.uri`: the location of the log call, which log headers show. For a record with a traceback it also carries `record.spark.exc_filepath`, `record.spark.exc_filename`, `record.spark.exc_lineno` and `record.spark.exc_function`: the frame where the exception was raised, which the `COMPACT` traceback line shows. The filter normalises both paths and leaves line numbers and function names as they are.

---

### TracebackPolicyFilter

Marks log records that carry exception info so downstream formatters apply traceback policy correctly. Sets `record._spark_exc = True` and populates `record.spark` with structured exception data.

Attached automatically when `configure()` is called with a `traceback_policy` setting.

---

### ContextFilter

Copies fields bound with `bound_context()` onto every record, so they appear as top-level keys in JSON output and can be named in a stdlib format string. Not attached by `configure()`; add it yourself, normally to the handler so it also covers records that other loggers propagate to it.

```python
from logspark.Filters import ContextFilter, bound_context
from logspark.Handlers import SparkJsonHandler

handler = SparkJsonHandler()
handler.addFilter(ContextFilter())

with bound_context(request_id="r-1"):
    logger.info("handled")  # {"message": "handled", "request_id": "r-1", ...}
```

`bound_context()` is backed by `contextvars`: a binding is local to the current thread or asyncio task, blocks nest, and the previous bindings come back on exit. `get_bound_context()` returns the current bindings as a read-only mapping.

A bound field never replaces what the record already has. A field passed with `extra=` on the log call wins, and a field named like a `LogRecord` attribute (`name`, `msg`, `message` and so on) is written under `clash_prefix` plus the name.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `clash_prefix` | `str` | `"ctx_"` | Prefix for a field whose name is a `LogRecord` attribute |

---

### DDTraceInjectionFilter

Injects Datadog trace correlation fields (`dd_trace_id`, `dd_span_id`) into log records when `ddtrace` is active and a span is running. Attached automatically when `ddtrace` is importable. No configuration required.

---

## Formatters

Formatters render the final string written to a destination. Owned by handlers, not the logger. See [Glossary: Formatter](glossary.md#formatter).

---

### SparkBaseFormatter

Base formatter with traceback policy support. Used as the fallback when color output is unavailable.

```python
from logspark.Formatters import SparkBaseFormatter
from logspark.Types.Options import TracebackOptions

fmt = SparkBaseFormatter(
    fmt="%(asctime)s %(levelname)s %(message)s",
    tb_policy=TracebackOptions.COMPACT,
    multiline=True,
)
```

| Parameter | Type | Default | Description |
|---|---|---|---|
| `fmt` | `str \| None` | `None` | stdlib format string |
| `datefmt` | `str \| None` | `None` | strftime date format |
| `tb_policy` | [`TracebackOptions`](glossary.md#tracebackoptions) | `None` | Traceback rendering policy |
| `multiline` | `bool` | `True` | Allow multiline output |

---

### SparkColorFormatter

Extends `SparkBaseFormatter` with ANSI color coding by log level. Used automatically by [`SparkTerminalHandler`](#sparkterminalhandler) on color-compatible terminals.

---

### SparkJsonFormatter

Wraps `python-json-logger` to enforce the single-line JSON output invariant. Used by [`SparkJsonHandler`](#sparkjsonhandler). Tracebacks are flattened to single-line strings before serialization.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `drop_fields` | `Iterable[str]` | `("color_message",)` | Record attributes left out of the output; pass `()` to keep everything |

A record that carries LogSpark's attributes gets a `filepath` key with the resolved path in POSIX form. Other keyword arguments go to `python-json-logger`'s `JsonFormatter`.

---

## Options

### TracebackOptions

```python
from logspark.Types.Options import TracebackOptions
```

| Value | Description |
|---|---|
| `TracebackOptions.COMPACT` | Exception type, message, and single frame location. Default. |
| `TracebackOptions.FULL` | Full traceback with all frames |
| `TracebackOptions.HIDE` | Exception type and message only |

See [Output Modes: Traceback policy](output-modes.md#traceback-policy).

---

### PathResolutionSetting

```python
from logspark.Types.Options import PathResolutionSetting
```

| Value | Description |
|---|---|
| `PathResolutionSetting.RELATIVE` | Relative to project root. Default. |
| `PathResolutionSetting.ABSOLUTE` | Full absolute path |
| `PathResolutionSetting.FILE` | Filename only |

See [Output Modes: Path resolution](output-modes.md#path-resolution).

---

### SparkRichHandlerSettings

```python
from logspark.Types.Options import SparkRichHandlerSettings
```

Dataclass for advanced layout configuration passed to [`SparkRichHandler`](#sparkrichhandler). All fields are optional; defaults apply when the dataclass is instantiated with no arguments.

See the `SparkRichHandler` parameter table above for field descriptions.

---

## Exceptions

| Exception | Raised when |
|---|---|
| `FrozenClassException` | Any mutation attempt on a frozen logger: `addHandler()`, `addFilter()`, `configure()`, `eject_handlers()`, etc. |
| `InvalidConfigurationError` | Configuration parameters are invalid or the logger has no handlers when `is_configured` is set |
| `UnfrozenGlobalOperationError` | An operation requires a frozen logger, e.g. `SparkLogManager.unify(spark_logger_instance=logger)` before freeze |
| `MissingDependencyException` | A handler or formatter requires a package that is not installed (`rich`, `python-json-logger`) |
| `SparkLoggerUnconfiguredUsageWarning` | A log call was made before `configure()`. Emitted once per process. |
| `SparkLoggerDuplicatedHandlerWarning` | `addHandler()` was called with a handler type already present and `dedupe=False` |
| `SparkLoggerDuplicatedFilterWarning` | `addFilter()` was called with a filter type already present and `dedupe=False` |
