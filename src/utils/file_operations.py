"""Platform-aware file operations for local project data."""

import os
import sys
import time
from pathlib import Path

_RENAME_DELAYS = (0.05, 0.1, 0.2, 0.4)
DOWNLOAD_RENAME_DELAYS = (*_RENAME_DELAYS, 0.8, 1.6, 2.0, 2.0)


def rename_path(
    source: Path, target: Path, *, replace: bool = False, retry_delays: tuple[float, ...] = _RENAME_DELAYS
) -> None:
    """Preserve rename/replace semantics while allowing short-lived Windows handles to close."""
    for attempt in range(len(retry_delays) + 1):
        try:
            operation = os.replace if replace else os.rename
            operation(source, target)
            return
        except OSError as error:
            if (
                sys.platform != "win32"
                or getattr(error, "winerror", None) not in {5, 32, 33}
                or attempt == len(retry_delays)
            ):
                raise
            time.sleep(retry_delays[attempt])


def move_to_trash(path: Path) -> None:
    """Use the OS trash, never a permanent-delete fallback."""
    try:
        if sys.platform == "win32":
            # Require IFileOperation with recycling. Avoid the legacy SHFileOperation fallback.
            from send2trash.win.modern import send2trash
        elif sys.platform == "darwin":
            from send2trash.mac.modern import send2trash
        else:
            from send2trash import send2trash

        send2trash(str(path.absolute()))
    except OSError:
        raise
    except Exception as error:
        raise OSError("System trash is unavailable") from error
    if path.exists():
        raise OSError("The system did not move the item to trash")
