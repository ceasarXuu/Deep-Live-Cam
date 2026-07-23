"""Background worker for a single processed preview frame."""

from __future__ import annotations

import traceback
from collections.abc import Callable
from typing import Any, Sequence

from PySide6.QtCore import QThread, Signal

from modules.progress import (
    CancellationToken,
    ProgressPlan,
    ProgressStage,
    ProgressTracker,
    TaskCancelled,
    TaskState,
)


def process_preview_frame(
    *,
    source_path: str,
    target_path: str,
    frame_number: int,
    processors: Sequence[Any],
    read_target: Callable[[str, int], Any],
    read_source: Callable[[str], Any],
    get_source_face: Callable[[Any], Any],
    nsfw_checker: Callable[[Any], bool],
    progress_tracker: ProgressTracker,
    cancel_token: CancellationToken,
):
    """Process one preview frame using only explicit processor outcomes."""
    progress_tracker.start_stage(
        ProgressStage.PREPARE,
        total=1,
        unit="帧",
        message="读取预览帧",
    )
    cancel_token.raise_if_cancelled()
    target_frame = read_target(target_path, frame_number)
    if target_frame is None:
        progress_tracker.failed_status("Unable to read target media")
        return None
    if nsfw_checker(target_frame):
        progress_tracker.failed_status("Processing ignored!")
        return None
    source_face = get_source_face(read_source(source_path))
    progress_tracker.update(1, message="预览素材已准备")
    progress_tracker.complete_stage()

    progress_tracker.start_stage(
        ProgressStage.MODEL_PREPARE,
        message="准备预览处理模型",
    )
    for processor in processors:
        cancel_token.raise_if_cancelled()
        for check_name in ("pre_check", "pre_start"):
            check = getattr(processor, check_name, None)
            if check is not None and check() is False:
                message = (
                    progress_tracker.snapshot.message
                    or f"{getattr(processor, 'NAME', 'processor')} "
                    "准备失败"
                )
                progress_tracker.failed_status(message)
                return None
    progress_tracker.complete_stage("预览模型准备完成")

    current_frame = target_frame
    for processor in processors:
        cancel_token.raise_if_cancelled()
        name = str(getattr(processor, "NAME", ""))
        stage = (
            ProgressStage.ENHANCE
            if "ENHANCER" in name
            else ProgressStage.SWAP
        )
        progress_tracker.start_stage(
            stage,
            total=1,
            unit="步",
            message=f"运行 {name or 'frame processor'}",
        )
        current_frame = processor.process_frame(source_face, current_frame)
        progress_tracker.update(1)
        progress_tracker.complete_stage()

    cancel_token.raise_if_cancelled()
    progress_tracker.start_stage(
        ProgressStage.VERIFY,
        total=1,
        unit="帧",
        message="验证预览结果",
    )
    if current_frame is None:
        progress_tracker.failed_status("Preview processing failed")
        return None
    progress_tracker.update(1)
    progress_tracker.complete_stage()
    return current_frame


class PreviewWorker(QThread):
    """Runs preview inference away from the Qt event loop."""

    failed = Signal(str)
    frameReady = Signal(object)
    progressChanged = Signal(object)

    def __init__(
        self,
        process_frame: Callable,
        progress_plan: ProgressPlan,
        *,
        false_status: str = "Preview processing failed",
    ):
        super().__init__()
        self._process_frame = process_frame
        self._false_status = false_status
        self.cancel_token = CancellationToken()
        self.progress_tracker = ProgressTracker(
            progress_plan,
            publish=self.progressChanged.emit,
        )

    def run(self) -> None:
        print("[DLC.UI] preview_worker event=start")
        try:
            frame = self._process_frame(
                progress_tracker=self.progress_tracker,
                cancel_token=self.cancel_token,
            )
            self.cancel_token.raise_if_cancelled()
            if frame is None:
                if self.progress_tracker.snapshot.state is not TaskState.FAILED:
                    self.progress_tracker.failed_status(self._false_status)
                self.failed.emit(self._false_status)
                return
            self.progress_tracker.succeeded(message="预览已更新")
            self.frameReady.emit(frame)
        except TaskCancelled:
            self.progress_tracker.cancelled("预览已取消")
        except Exception as error:
            traceback.print_exc()
            self.progress_tracker.failed(error)
            self.failed.emit(str(error))
        finally:
            print("[DLC.UI] preview_worker event=finish")
