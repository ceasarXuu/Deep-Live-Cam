"""Progress adapters shared by disk-based frame processors."""

from __future__ import annotations

from threading import Lock
from typing import Any, Callable, List

from modules.progress import CancellationToken, ProgressTracker


class TaskProgressSink:
    """Update terminal and task progress together at safe frame boundaries."""

    def __init__(
        self,
        terminal_progress: Any,
        progress_tracker: ProgressTracker | None,
        cancel_token: CancellationToken | None,
    ):
        self._terminal_progress = terminal_progress
        self._progress_tracker = progress_tracker
        self._cancel_token = cancel_token
        self._completed = 0
        self._lock = Lock()

    @property
    def n(self) -> int:
        return self._completed

    def update(self, amount: int = 1) -> None:
        if self._cancel_token is not None:
            self._cancel_token.raise_if_cancelled()
        with self._lock:
            self._completed += amount
            self._terminal_progress.update(amount)
            if self._progress_tracker is not None:
                self._progress_tracker.update(self._completed)


def process_frame_batch(
    source_path: str,
    paths: List[str],
    process_frames: Callable[[str, List[str], Any], Any],
    progress: Any,
    cancel_token: CancellationToken | None,
) -> Any:
    if cancel_token is not None:
        cancel_token.raise_if_cancelled()
    return process_frames(source_path, paths, progress)
