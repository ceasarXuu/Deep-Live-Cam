"""File-task lifecycle coordination for progress and staged outputs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable, Sequence

from modules.progress import (
    CancellationToken,
    ProgressPlan,
    ProgressStage,
    ProgressTracker,
    TaskCancelled,
)
from modules.utilities import (
    cleanup_task_artifacts,
    get_staged_output_path,
    has_image_extension,
)
from modules.task_runtime import activate


@dataclass(frozen=True)
class FileTaskContext:
    tracker: ProgressTracker
    cancel_token: CancellationToken
    target_path: str
    staged_output_path: str

    @classmethod
    def create(
        cls,
        *,
        target_path: str,
        output_path: str,
        frame_processors: Iterable[str],
        audio_enabled: bool,
        tracker: ProgressTracker | None,
        cancel_token: CancellationToken | None,
    ) -> "FileTaskContext":
        enhancer_enabled = any(
            name.startswith("face_enhancer")
            for name in frame_processors
        )
        if tracker is None:
            if has_image_extension(target_path or ""):
                plan = ProgressPlan.image(
                    enhancer_enabled=enhancer_enabled
                )
            else:
                plan = ProgressPlan.video(
                    enhancer_enabled=enhancer_enabled,
                    audio_enabled=audio_enabled,
                )
            tracker = ProgressTracker(plan)
        return cls(
            tracker=tracker,
            cancel_token=cancel_token or CancellationToken(),
            target_path=target_path,
            staged_output_path=get_staged_output_path(
                output_path,
                tracker.snapshot.task_id,
            ),
        )

    def execute(
        self,
        process: Callable[
            [ProgressTracker, CancellationToken, str],
            None,
        ],
    ) -> None:
        try:
            with activate(self.tracker, self.cancel_token):
                process(
                    self.tracker,
                    self.cancel_token,
                    self.staged_output_path,
                )
            if self.tracker.snapshot.state.value == "failed":
                self._cleanup()
        except TaskCancelled:
            self._cleanup()
            self.tracker.cancelled("处理已安全取消")
        except Exception as error:
            self._cleanup()
            self.tracker.failed(error)
            raise

    def _cleanup(self) -> None:
        cleanup_task_artifacts(
            self.target_path,
            self.staged_output_path,
        )


def prepare_file_processors(
    *,
    tracker: ProgressTracker,
    cancel_token: CancellationToken,
    processors: Sequence,
    report_status: Callable[[str], None],
) -> bool:
    tracker.start_stage(
        ProgressStage.PREPARE,
        message="检查输入",
    )
    cancel_token.raise_if_cancelled()
    tracker.complete_stage("输入检查完成")

    for processor in processors:
        if not processor.pre_check():
            message = f"{processor.NAME} 模型检查失败"
            report_status(message)
            tracker.failed_status(message)
            return False
        cancel_token.raise_if_cancelled()

    tracker.start_stage(
        ProgressStage.MODEL_PREPARE,
        message="加载并准备模型",
    )
    for processor in processors:
        if not processor.pre_start():
            message = f"{processor.NAME} 准备失败"
            report_status(message)
            tracker.failed_status(message)
            return False
        cancel_token.raise_if_cancelled()
    tracker.complete_stage("模型准备完成")
    return True
