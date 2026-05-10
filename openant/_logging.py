"""
CLI-only colored logging setup.

Library users configure their own logging; this module is only invoked
from the openant CLI entry point. Colors are emitted via ANSI escape
codes and auto-disabled when the output stream is not a TTY (so piping
through `tee`, redirecting to a file, or setting NO_COLOR keeps the log
plain). Set FORCE_COLOR=1 to override TTY detection.
"""
import dataclasses
import logging
import os
import sys
from enum import Enum


_RESET = "\x1b[0m"
_DIM = "\x1b[2m"
_BOLD = "\x1b[1m"
_GREY = "\x1b[38;5;245m"  # mid-grey on 256-color palette
_PAGE = "\x1b[35m"           # magenta for ANT+ page references
_DEVICE = "\x1b[1;34m"       # bold blue for device identifiers

_LEVEL_COLOR = {
    logging.DEBUG: "\x1b[36m",         # cyan
    logging.INFO: "\x1b[32m",          # green
    logging.WARNING: "\x1b[33m",       # yellow
    logging.ERROR: "\x1b[31m",         # red
    logging.CRITICAL: "\x1b[1;31m",    # bold red
}


def _color_enabled(stream) -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return hasattr(stream, "isatty") and stream.isatty()


class ColorFormatter(logging.Formatter):
    """Formats records as `time [LEVEL] logger: message` with ANSI colors."""

    def __init__(self, use_color: bool):
        super().__init__()
        self._use_color = use_color

    def format(self, record: logging.LogRecord) -> str:
        time = self.formatTime(record, "%H:%M:%S")
        level = record.levelname
        logger = record.name
        message = record.getMessage()

        if record.exc_info and not record.exc_text:
            record.exc_text = self.formatException(record.exc_info)

        if self._use_color:
            color = _LEVEL_COLOR.get(record.levelno, "")
            time_part = f"{_DIM}{time}{_RESET}"
            level_part = f"{color}{level:<8}{_RESET}"
            logger_part = f"{_DIM}{logger}{_RESET}"
        else:
            time_part = time
            level_part = f"{level:<8}"
            logger_part = logger

        line = f"{time_part} {level_part} {logger_part}: {message}"
        if record.exc_text:
            line = f"{line}\n{record.exc_text}"
        return line


def format_page(label, use_color=None) -> str:
    """
    Wrap an ANT+ data-page reference (e.g. ``"0x01 Light States"``) in the
    page color so it stands out in log lines and console prints. Caller
    formats the label itself; this helper only adds the color codes.
    Defaults to stderr-TTY color detection (most call sites are log
    messages); pass ``use_color`` explicitly for stdout-targeted use.
    """
    text = str(label)
    if use_color is None:
        use_color = _color_enabled(sys.stderr)
    if not use_color:
        return text
    return f"{_PAGE}{text}{_RESET}"


def format_device(device, use_color=None) -> str:
    """
    Wrap a device identifier (an AntPlusDevice instance or any string-able
    object) in the device color so it pops out from the rest of the line.
    """
    text = str(device)
    if use_color is None:
        use_color = _color_enabled(sys.stderr)
    if not use_color:
        return text
    return f"{_DEVICE}{text}{_RESET}"


def _format_scalar(value) -> str:
    """Render a non-dataclass field value: enums by name, floats trimmed."""
    if isinstance(value, Enum):
        return value.name
    if isinstance(value, float):
        return f"{value:g}"
    return repr(value) if isinstance(value, str) else str(value)


def _render_key(name: str, width: int, use_color: bool) -> str:
    if use_color:
        return f"{_GREY}{name:<{width}} ={_RESET}"
    return f"{name:<{width}} ="


def format_dataclass(obj, indent: str = "  ", use_color=None, _depth: int = 0) -> str:
    """
    Pretty-print a dataclass instance as one ``key = value`` per indented
    line, with the ``key =`` portion rendered in grey when colour is on.
    Recurses into nested dataclasses and into lists / dicts of dataclasses.
    Falls back to ``repr(obj)`` for non-dataclass inputs. Auto-detects
    color from sys.stdout unless ``use_color`` is set explicitly.
    """
    if not dataclasses.is_dataclass(obj):
        return repr(obj)
    if use_color is None:
        use_color = _color_enabled(sys.stdout)

    prefix = indent * (_depth + 1)
    fields = dataclasses.fields(obj)
    width = max((len(f.name) for f in fields), default=0)

    lines = []
    for field in fields:
        name = field.name
        value = getattr(obj, name)
        key = _render_key(name, width, use_color)

        if dataclasses.is_dataclass(value):
            lines.append(f"{prefix}{key}")
            lines.append(format_dataclass(value, indent, use_color, _depth + 1))
        elif isinstance(value, list) and value and all(
            dataclasses.is_dataclass(item) for item in value
        ):
            lines.append(f"{prefix}{key}")
            for i, item in enumerate(value):
                lines.append(f"{prefix}{indent}[{i}]")
                lines.append(format_dataclass(item, indent, use_color, _depth + 2))
        elif isinstance(value, dict) and value and all(
            dataclasses.is_dataclass(item) for item in value.values()
        ):
            lines.append(f"{prefix}{key}")
            for k, item in value.items():
                lines.append(f"{prefix}{indent}[{k!r}]")
                lines.append(format_dataclass(item, indent, use_color, _depth + 2))
        else:
            lines.append(f"{prefix}{key} {_format_scalar(value)}")
    return "\n".join(lines)


def setup_logging(level_name: str) -> None:
    """Install a single stderr handler with ColorFormatter at the given level."""
    handler = logging.StreamHandler(stream=sys.stderr)
    handler.setFormatter(ColorFormatter(use_color=_color_enabled(sys.stderr)))

    root = logging.getLogger()
    root.setLevel(logging.getLevelName(level_name))

    # Replace any pre-existing handlers so re-runs (e.g. test harnesses) don't
    # double up on output and so we never inherit a plain default handler.
    for existing in list(root.handlers):
        root.removeHandler(existing)
    root.addHandler(handler)
