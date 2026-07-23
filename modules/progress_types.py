"""Shared progress states and cooperative cancellation primitives."""

from __future__ import annotations

import threading
from enum import Enum
from typing import Callable, TypeVar


T = TypeVar("T")


class TaskState(str, Enum):
    IDLE = "idle"
    PREPARING = "preparing"
    RUNNING = "running"
    CANCELLING = "cancelling"
    CANCELLED = "cancelled"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    LIVE = "live"


class ProgressStage(str, Enum):
    PREPARE = "prepare"
    MODEL_DOWNLOAD = "model_download"
    MODEL_PREPARE = "model_prepare"
    DETECT = "detect"
    SWAP = "swap"
    ENHANCE = "enhance"
    ENCODE = "encode"
    AUDIO = "audio"
    VERIFY = "verify"
    LIVE_START = "live_start"
    FIRST_FRAME = "first_frame"
    LIVE_RUNNING = "live_running"


class TaskCancelled(BaseException):
    """Internal control flow for cooperative cancellation, not a task error."""


class CancellationToken:
    def __init__(self):
        self._event = threading.Event()
        self._lock = threading.Lock()

    @property
    def is_cancelled(self) -> bool:
        return self._event.is_set()

    def request_cancel(self) -> bool:
        with self._lock:
            if self._event.is_set():
                return False
            self._event.set()
            return True

    def raise_if_cancelled(self) -> None:
        if self._event.is_set():
            raise TaskCancelled()

    def run_if_active(self, action: Callable[[], T]) -> T:
        """Run a final commit atomically against cancellation requests."""
        with self._lock:
            if self._event.is_set():
                raise TaskCancelled()
            return action()
