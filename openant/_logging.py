"""
CLI-only colored logging setup.

Library users configure their own logging; this module is only invoked
from the openant CLI entry point. Colors are emitted via ANSI escape
codes and auto-disabled when the output stream is not a TTY (so piping
through `tee`, redirecting to a file, or setting NO_COLOR keeps the log
plain). Set FORCE_COLOR=1 to override TTY detection.
"""
import logging
import os
import sys


_RESET = "\x1b[0m"
_DIM = "\x1b[2m"
_BOLD = "\x1b[1m"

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
