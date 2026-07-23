"""Live-camera startup and structured runtime progress reporting."""

from __future__ import annotations

import threading
import traceback
from typing import Callable

from PySide6.QtCore import QThread, Signal

from modules.progress import (
    CancellationToken,
    ProgressStage,
    ProgressTracker,
    TaskCancelled,
)
from modules.video_capture import VideoCapturer


class LiveProgressReporter:
    def __init__(self, tracker: ProgressTracker):
        self.tracker = tracker
        self._dropped_frames = 0
        self._lock = threading.Lock()

    def opening_camera(self) -> None:
        self.tracker.start_stage(
            ProgressStage.LIVE_START,
            message="正在打开摄像头",
        )

    def preparing_models(self) -> None:
        self.tracker.complete_stage("摄像头已打开")
        self.tracker.start_stage(
            ProgressStage.MODEL_PREPARE,
            message="正在准备实时处理模型",
        )

    def waiting_for_first_frame(self) -> None:
        self.tracker.complete_stage("实时处理模型已准备")
        self.tracker.start_stage(
            ProgressStage.FIRST_FRAME,
            message="等待首个处理帧",
        )

    def frame_dropped(self, count: int = 1) -> None:
        with self._lock:
            self._dropped_frames += max(0, count)

    def frame_processed(
        self,
        *,
        fps: float,
        frame_time_ms: float,
        target_fps: float | None = None,
    ) -> None:
        with self._lock:
            dropped_frames = self._dropped_frames
        performance_limited = bool(
            target_fps
            and target_fps > 0
            and fps > 0
            and fps < target_fps * 0.5
        )
        self.tracker.live(
            fps=fps,
            frame_time_ms=frame_time_ms,
            dropped_frames=dropped_frames,
            performance_limited=performance_limited,
        )

    def failed(self, error: BaseException) -> None:
        self.tracker.failed(error)

    def failed_status(self, message: str) -> None:
        self.tracker.failed_status(message)

    def stopped(self) -> None:
        self.tracker.idle("实时处理已停止")


class LiveStartupWorker(QThread):
    ready = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(
        self,
        *,
        camera_index: int,
        reporter: LiveProgressReporter,
        prepare_models: Callable[[], None],
        capture_factory: Callable[[int], VideoCapturer] = VideoCapturer,
    ):
        super().__init__()
        self._camera_index = camera_index
        self._reporter = reporter
        self._prepare_models = prepare_models
        self._capture_factory = capture_factory
        self.cancel_token = CancellationToken()
        self.progress_tracker = reporter.tracker

    def run(self) -> None:
        capture = None
        try:
            self._reporter.opening_camera()
            self.cancel_token.raise_if_cancelled()
            capture = self._capture_factory(self._camera_index)
            if not capture.start(960, 540, 60):
                message = "Failed to start camera"
                self._reporter.failed_status(message)
                self.failed.emit(message)
                return
            self.cancel_token.raise_if_cancelled()
            self._reporter.preparing_models()
            if self._prepare_models() is False:
                message = "Failed to prepare live models"
                capture.release()
                self._reporter.failed_status(message)
                self.failed.emit(message)
                return
            self.cancel_token.raise_if_cancelled()
            self._reporter.waiting_for_first_frame()
            self.ready.emit(capture)
        except TaskCancelled:
            if capture is not None:
                capture.release()
            self._reporter.tracker.cancelled("实时启动已取消")
            self.cancelled.emit()
        except Exception as error:
            traceback.print_exc()
            if capture is not None:
                capture.release()
            self._reporter.failed(error)
            self.failed.emit(str(error))
