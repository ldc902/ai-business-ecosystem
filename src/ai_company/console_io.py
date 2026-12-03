from __future__ import annotations

import sys
from typing import TextIO


def _set_utf8(stream: TextIO) -> None:
    """Select UTF-8 for text output when the active stream supports reconfiguration."""
    reconfigure = getattr(stream, "reconfigure", None)
    if not callable(reconfigure):
        return
    try:
        reconfigure(encoding="utf-8", errors="strict")
    except (OSError, ValueError):
        # Embedded shells and test capture streams may not allow reconfiguration.
        return


def configure_utf8_stdio() -> None:
    """Make CLI stdout/stderr UTF-8 on Windows, macOS and Linux when supported."""
    _set_utf8(sys.stdout)
    _set_utf8(sys.stderr)
