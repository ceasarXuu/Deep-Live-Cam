"""Thread-local access to the currently executing file task."""

from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Iterator

from modules.progress import CancellationToken, ProgressTracker


_RUNTIME = threading.local()


@contextmanager
def activate(
    tracker: ProgressTracker,
    cancel_token: CancellationToken,
) -> Iterator[None]:
    previous = getattr(_RUNTIME, "context", None)
    _RUNTIME.context = (tracker, cancel_token)
    try:
        yield
    finally:
        _RUNTIME.context = previous


def current() -> tuple[
    ProgressTracker | None,
    CancellationToken | None,
]:
    return getattr(_RUNTIME, "context", None) or (None, None)
